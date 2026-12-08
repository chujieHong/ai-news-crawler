"""数据访问层 — Article、Digest、Source 的 CRUD 操作（MySQL 版）。"""

import json
from typing import Any, Optional

from pymysql.connections import Connection

from crawler.storage.database import close_connection, get_connection
from crawler.storage.models import Article, ArticleStatus, Digest


class _BaseRepository:
    """仓库基类，封装 MySQL 连接获取与常用查询方法。"""

    def __init__(self, conn: Optional[Connection] = None):
        self._conn = conn

    @property
    def conn(self) -> Connection:
        if self._conn is not None:
            return self._conn
        return get_connection()

    def close(self):
        """释放数据库连接；线程本地连接由 close_connection 统一关闭。"""
        if self._conn is not None:
            try:
                self._conn.close()
            except Exception:
                pass
            self._conn = None
            return
        close_connection()

    def _fetchone(self, sql: str, params: tuple | list = ()) -> Optional[dict[str, Any]]:
        with self.conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchone()

    def _fetchall(self, sql: str, params: tuple | list = ()) -> list[dict[str, Any]]:
        with self.conn.cursor() as cur:
            cur.execute(sql, params)
            return list(cur.fetchall())

    def _execute(self, sql: str, params: tuple | list = (), commit: bool = True) -> tuple[int, int]:
        """执行写操作，返回 (影响行数 rowcount, 自增ID lastrowid)。"""
        with self.conn.cursor() as cur:
            cur.execute(sql, params)
            rowcount = cur.rowcount
            lastrowid = cur.lastrowid
        if commit:
            self.conn.commit()
        return rowcount, lastrowid


class ArticleRepository(_BaseRepository):
    """文章数据访问。"""

    def save(self, article: Article) -> int:
        """保存文章，如果 URL 已存在则更新抓取时间。"""
        self._execute(
            """INSERT INTO articles
               (source, url, title, author, published, content_text, content_html,
                category, status, fingerprint, language)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON DUPLICATE KEY UPDATE
               status = IF(status = 'new', 'new', status),
               fetched_at = CURRENT_TIMESTAMP""",
            (
                article.source, article.url, article.title, article.author,
                article.published, article.content_text, article.content_html,
                article.category, article.status.value, article.fingerprint,
                article.language,
            ),
        )
        row = self._fetchone("SELECT id FROM articles WHERE url = %s", (article.url,))
        return row["id"]

    def update_summary(self, article_id: int, summary: str, keywords: list[str],
                       relevance_score: float, status: str = "summarized"):
        """更新文章摘要、关键词、相关性评分。"""
        self._execute(
            """UPDATE articles SET summary = %s, keywords = %s, relevance_score = %s, status = %s
               WHERE id = %s""",
            (summary, json.dumps(keywords, ensure_ascii=False), relevance_score, status, article_id),
        )

    def update_status(self, article_id: int, status: str):
        self._execute("UPDATE articles SET status = %s WHERE id = %s", (status, article_id))

    def get_by_url(self, url: str) -> Optional[Article]:
        """通过 URL 查找文章。"""
        row = self._fetchone("SELECT * FROM articles WHERE url = %s", (url,))
        return self._row_to_article(row) if row else None

    def get_by_id(self, article_id: int) -> Optional[Article]:
        """通过 ID 查找文章。"""
        row = self._fetchone("SELECT * FROM articles WHERE id = %s", (article_id,))
        return self._row_to_article(row) if row else None

    def get_unprocessed(self, limit: int = 50) -> list[Article]:
        """获取尚未处理（未摘要）的文章。"""
        rows = self._fetchall(
            "SELECT * FROM articles WHERE status = 'new' ORDER BY fetched_at DESC LIMIT %s",
            (limit,),
        )
        return [self._row_to_article(r) for r in rows]

    # ---- 删除操作 ----

    def delete_by_id(self, article_id: int) -> bool:
        """删除单篇文章，返回是否成功。"""
        rowcount, _ = self._execute("DELETE FROM articles WHERE id = %s", (article_id,))
        return rowcount > 0

    def delete_by_ids(self, ids: list[int]) -> int:
        """批量删除文章，返回删除数量。"""
        if not ids:
            return 0
        placeholders = ",".join(["%s"] * len(ids))
        rowcount, _ = self._execute(
            f"DELETE FROM articles WHERE id IN ({placeholders})", ids
        )
        return rowcount

    def delete_by_topic(self, topic: str) -> int:
        """删除匹配某个主题词的全部文章（title / keywords / content_text LIKE）。"""
        pattern = f"%{topic}%"
        rowcount, _ = self._execute(
            """DELETE FROM articles
               WHERE title LIKE %s OR keywords LIKE %s OR content_text LIKE %s""",
            (pattern, pattern, pattern),
        )
        return rowcount

    # ---- 搜索 ----

    def search(self, query: str, limit: int = 20) -> list[Article]:
        """全文搜索 — MySQL FULLTEXT (ngram) 优先，无结果时回退 LIKE。"""
        rows = self._try_fulltext_search(query, limit)
        if rows:
            return [self._row_to_article(r) for r in rows]

        like_pattern = f"%{query}%"
        rows = self._fetchall(
            """SELECT * FROM articles
               WHERE title LIKE %s OR content_text LIKE %s
               ORDER BY fetched_at DESC LIMIT %s""",
            (like_pattern, like_pattern, limit),
        )
        return [self._row_to_article(r) for r in rows]

    def _try_fulltext_search(self, query: str, limit: int) -> list[dict[str, Any]]:
        """尝试 MySQL FULLTEXT 全文检索，失败或无结果返回空列表。"""
        clean = query.strip()
        if len(clean) < 2:
            # ngram 默认最小分词长度为 2，单字符直接走 LIKE
            return []
        try:
            return self._fetchall(
                """SELECT *, MATCH(title, content_text, summary) AGAINST(%s IN NATURAL LANGUAGE MODE) AS score
                   FROM articles
                   WHERE MATCH(title, content_text, summary) AGAINST(%s IN NATURAL LANGUAGE MODE)
                   ORDER BY score DESC LIMIT %s""",
                (clean, clean, limit),
            )
        except Exception:
            return []

    def get_recent(self, hours: int = 24, limit: int = 50) -> list[Article]:
        """获取最近 N 小时的文章。"""
        rows = self._fetchall(
            """SELECT * FROM articles
               WHERE fetched_at >= DATE_SUB(NOW(), INTERVAL %s HOUR)
               ORDER BY (published IS NULL) ASC, published DESC, fetched_at DESC
               LIMIT %s""",
            (hours, limit),
        )
        return [self._row_to_article(r) for r in rows]

    def get_articles_since(self, since: str, limit: int = 200) -> list[Article]:
        """获取 fetched_at >= since 的文章，用于日报增量窗口。"""
        rows = self._fetchall(
            """SELECT * FROM articles
               WHERE fetched_at >= %s
               ORDER BY (published IS NULL) ASC, published DESC, fetched_at DESC
               LIMIT %s""",
            (since, limit),
        )
        return [self._row_to_article(r) for r in rows]

    @staticmethod
    def _build_where_clause(conditions: list[str], params: list) -> tuple[str, list]:
        """安全地构建 WHERE 子句（所有条件均使用 %s 参数化防注入）。"""
        if not conditions:
            return "", params
        return "WHERE " + " AND ".join(conditions), params

    def get_topic_article_counts(self, topics: list[str]) -> dict[str, int]:
        """统计每个主题词匹配的文章数。"""
        counts = {}
        for topic in topics:
            pattern = f"%{topic}%"
            row = self._fetchone(
                """SELECT COUNT(*) AS cnt FROM articles
                   WHERE title LIKE %s OR keywords LIKE %s OR content_text LIKE %s""",
                (pattern, pattern, pattern),
            )
            counts[topic] = row["cnt"] if row else 0
        return counts

    def list_articles(
        self,
        page: int = 1,
        page_size: int = 20,
        source: str = "",
        category: str = "",
        days: int = 0,
        topic: str = "",
    ) -> tuple[list[Article], int]:
        """分页查询文章，支持按来源、分类、天数、主题词过滤。"""
        conditions = []
        params = []

        if source:
            conditions.append("source = %s")
            params.append(source)
        if category:
            conditions.append("category = %s")
            params.append(category)
        if days and days > 0:
            conditions.append("fetched_at >= DATE_SUB(NOW(), INTERVAL %s DAY)")
            params.append(days)
        if topic:
            pattern = f"%{topic}%"
            conditions.append(
                "(title LIKE %s OR keywords LIKE %s OR content_text LIKE %s)"
            )
            params.extend([pattern, pattern, pattern])

        where_clause, where_params = self._build_where_clause(conditions, params)

        total_row = self._fetchone(
            f"SELECT COUNT(*) AS cnt FROM articles {where_clause}", where_params
        )
        total = total_row["cnt"] if total_row else 0

        offset = (page - 1) * page_size
        rows = self._fetchall(
            f"""SELECT * FROM articles {where_clause}
               ORDER BY (published IS NULL) ASC, published DESC, fetched_at DESC
               LIMIT %s OFFSET %s""",
            where_params + [page_size, offset],
        )

        return [self._row_to_article(r) for r in rows], total

    def search_paginated(
        self, query: str, page: int = 1, page_size: int = 20
    ) -> tuple[list[Article], int]:
        """分页全文搜索 — MySQL FULLTEXT 优先，无结果时回退 LIKE。"""
        clean = query.strip()
        offset = (page - 1) * page_size

        if len(clean) >= 2:
            try:
                total_row = self._fetchone(
                    """SELECT COUNT(*) AS cnt FROM articles
                       WHERE MATCH(title, content_text, summary) AGAINST(%s IN NATURAL LANGUAGE MODE)""",
                    (clean,),
                )
                total = total_row["cnt"] if total_row else 0
                if total > 0:
                    rows = self._fetchall(
                        """SELECT *, MATCH(title, content_text, summary) AGAINST(%s IN NATURAL LANGUAGE MODE) AS score
                           FROM articles
                           WHERE MATCH(title, content_text, summary) AGAINST(%s IN NATURAL LANGUAGE MODE)
                           ORDER BY score DESC LIMIT %s OFFSET %s""",
                        (clean, clean, page_size, offset),
                    )
                    return [self._row_to_article(r) for r in rows], total
            except Exception:
                pass

        like = f"%{query}%"
        total_row = self._fetchone(
            """SELECT COUNT(*) AS cnt FROM articles
               WHERE title LIKE %s OR content_text LIKE %s""",
            (like, like),
        )
        total = total_row["cnt"] if total_row else 0
        rows = self._fetchall(
            """SELECT * FROM articles
               WHERE title LIKE %s OR content_text LIKE %s
               ORDER BY fetched_at DESC LIMIT %s OFFSET %s""",
            (like, like, page_size, offset),
        )
        return [self._row_to_article(r) for r in rows], total

    def get_all_urls_and_fingerprints(self) -> tuple[list[str], list[str]]:
        """获取所有已存储的 URL 和指纹，用于初始化去重器。"""
        rows = self._fetchall(
            "SELECT url, fingerprint FROM articles WHERE fingerprint != ''"
        )
        urls = [r["url"] for r in rows]
        fps = [r["fingerprint"] for r in rows]
        return urls, fps

    def get_stats(self) -> dict[str, Any]:
        """获取文章统计信息（总数、今日新增、各数据源分组计数）。"""
        total_row = self._fetchone("SELECT COUNT(*) AS cnt FROM articles")
        today_row = self._fetchone(
            "SELECT COUNT(*) AS cnt FROM articles WHERE DATE(fetched_at) = CURDATE()"
        )
        sources = self._fetchall(
            "SELECT source, COUNT(*) AS cnt FROM articles GROUP BY source ORDER BY cnt DESC"
        )
        return {
            "total_articles": total_row["cnt"] if total_row else 0,
            "today_articles": today_row["cnt"] if today_row else 0,
            "sources": [{"name": s["source"], "count": s["cnt"]} for s in sources],
        }

    @staticmethod
    def _row_to_article(row: dict[str, Any]) -> Article:
        return Article(
            id=row["id"],
            source=row["source"],
            url=row["url"],
            title=row["title"],
            author=row["author"],
            published=row["published"],
            fetched_at=row["fetched_at"],
            content_text=row["content_text"],
            content_html=row["content_html"],
            summary=row["summary"],
            keywords=json.loads(row["keywords"]) if row["keywords"] else [],
            relevance_score=row["relevance_score"],
            category=row["category"],
            status=ArticleStatus(row["status"]) if row["status"] else ArticleStatus.NEW,
            fingerprint=row["fingerprint"] or "",
            language=row["language"] or "zh",
        )


class DigestRepository(_BaseRepository):
    """日报数据访问。"""

    def save(self, digest: Digest, article_ids: list[int]) -> int:
        _, digest_id = self._execute(
            """INSERT INTO digests (title, period_start, period_end, summary)
               VALUES (%s, %s, %s, %s)""",
            (digest.title, digest.period_start, digest.period_end, digest.summary),
            commit=False,
        )
        for aid in article_ids:
            self._execute(
                "INSERT IGNORE INTO digest_articles (digest_id, article_id) VALUES (%s, %s)",
                (digest_id, aid),
                commit=False,
            )
        self.conn.commit()
        return digest_id

    def get_last_created_at(self) -> Optional[str]:
        """最近一次日报的创建时刻；从未发过返回 None。"""
        row = self._fetchone(
            "SELECT created_at FROM digests ORDER BY created_at DESC LIMIT 1"
        )
        if not row or not row["created_at"]:
            return None
        val = row["created_at"]
        return val.strftime("%Y-%m-%d %H:%M:%S") if hasattr(val, "strftime") else str(val)


class SourceStateRepository(_BaseRepository):
    """数据源状态跟踪。"""

    def get_cursor(self, source_name: str) -> Optional[str]:
        row = self._fetchone(
            "SELECT last_cursor FROM source_states WHERE source_name = %s",
            (source_name,),
        )
        return row["last_cursor"] if row else None

    def update_cursor(self, source_name: str, cursor: str):
        self._execute(
            """INSERT INTO source_states (source_name, last_cursor, last_fetched_at)
               VALUES (%s, %s, CURRENT_TIMESTAMP)
               ON DUPLICATE KEY UPDATE
               last_cursor = %s, last_fetched_at = CURRENT_TIMESTAMP""",
            (source_name, cursor, cursor),
        )

    def record_error(self, source_name: str, error: str):
        self._execute(
            """INSERT INTO source_states (source_name, last_error, error_count, last_fetched_at)
               VALUES (%s, %s, 1, CURRENT_TIMESTAMP)
               ON DUPLICATE KEY UPDATE
               last_error = %s, error_count = error_count + 1, last_fetched_at = CURRENT_TIMESTAMP""",
            (source_name, error, error),
        )
