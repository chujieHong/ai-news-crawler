"""数据访问层 — Article、Digest、Source 的 CRUD 操作。"""

import json
import sqlite3
from datetime import datetime
from typing import Optional

from crawler.storage.database import close_connection, get_connection
from crawler.storage.models import Article, ArticleStatus, Digest


class ArticleRepository:
    """文章数据访问。"""

    def __init__(self, conn: Optional[sqlite3.Connection] = None):
        self._conn = conn

    @property
    def conn(self) -> sqlite3.Connection:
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

    def save(self, article: Article) -> int:
        """保存文章，重复 URL 则更新。"""
        self.conn.execute(
            """INSERT INTO articles
               (source, url, title, author, published, content_text, content_html,
                category, status, fingerprint, language)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(url) DO UPDATE SET
               status = CASE WHEN articles.status = 'new' THEN 'new' ELSE articles.status END,
               fetched_at = CURRENT_TIMESTAMP""",
            (
                article.source, article.url, article.title, article.author,
                article.published, article.content_text, article.content_html,
                article.category, article.status.value, article.fingerprint,
                article.language,
            ),
        )
        self.conn.commit()
        return self.conn.execute(
            "SELECT id FROM articles WHERE url = ?", (article.url,)
        ).fetchone()[0]

    def update_summary(self, article_id: int, summary: str, keywords: list[str],
                       relevance_score: float, status: str = "summarized"):
        """更新文章摘要、关键词、相关性评分。"""
        self.conn.execute(
            """UPDATE articles SET summary = ?, keywords = ?, relevance_score = ?, status = ?
               WHERE id = ?""",
            (summary, json.dumps(keywords, ensure_ascii=False), relevance_score, status, article_id),
        )
        self.conn.commit()

    def update_status(self, article_id: int, status: str):
        self.conn.execute("UPDATE articles SET status = ? WHERE id = ?", (status, article_id))
        self.conn.commit()

    def get_by_url(self, url: str) -> Optional[Article]:
        """通过 URL 查找文章。"""
        row = self.conn.execute(
            "SELECT * FROM articles WHERE url = ?", (url,)
        ).fetchone()
        return self._row_to_article(row) if row else None

    def get_by_id(self, article_id: int) -> Optional[Article]:
        """通过 ID 查找文章。"""
        row = self.conn.execute(
            "SELECT * FROM articles WHERE id = ?", (article_id,)
        ).fetchone()
        return self._row_to_article(row) if row else None

    def get_unprocessed(self, limit: int = 50) -> list[Article]:
        """获取尚未处理（未摘要）的文章。"""
        rows = self.conn.execute(
            "SELECT * FROM articles WHERE status = 'new' ORDER BY fetched_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [self._row_to_article(r) for r in rows]

    # ---- 删除操作 ----

    def delete_by_id(self, article_id: int) -> bool:
        """删除单篇文章，返回是否成功。FTS 索引由触发器自动同步。"""
        cursor = self.conn.execute("DELETE FROM articles WHERE id = ?", (article_id,))
        self.conn.commit()
        return cursor.rowcount > 0

    def delete_by_ids(self, ids: list[int]) -> int:
        """批量删除文章，返回删除数量。"""
        if not ids:
            return 0
        placeholders = ",".join("?" * len(ids))
        cursor = self.conn.execute(
            f"DELETE FROM articles WHERE id IN ({placeholders})", ids
        )
        self.conn.commit()
        return cursor.rowcount

    def delete_by_topic(self, topic: str) -> int:
        """删除匹配某个主题词的全部文章（title / keywords / content_text LIKE）。"""
        pattern = f"%{topic}%"
        cursor = self.conn.execute(
            """DELETE FROM articles
               WHERE title LIKE ? OR keywords LIKE ? OR content_text LIKE ?""",
            (pattern, pattern, pattern),
        )
        self.conn.commit()
        return cursor.rowcount

    # ---- 搜索 ----

    def search(self, query: str, limit: int = 20) -> list[Article]:
        """全文搜索 — FTS5 优先，失败或零结果时回退 LIKE。

        对用户输入做安全转义，防止 FTS5 特殊字符（如 \", *, AND, OR）
        被误解析为查询语法导致报错。

        FTS5 默认分词器不支持中文（需显式配置），中文查询时 FTS5 可能
        返回 0 行，此时自动回退到 LIKE 做子串匹配。
        """
        rows = self._try_fts5_search(query, limit)
        if rows is not None:
            return [self._row_to_article(r) for r in rows]

        # FTS5 失败或 0 结果 → LIKE
        like_pattern = f"%{query}%"
        rows = self.conn.execute(
            """SELECT * FROM articles
               WHERE title LIKE ? OR content_text LIKE ?
               ORDER BY fetched_at DESC LIMIT ?""",
            (like_pattern, like_pattern, limit),
        ).fetchall()
        return [self._row_to_article(r) for r in rows]

    def _try_fts5_search(self, query: str, limit: int) -> Optional[list[sqlite3.Row]]:
        """尝试 FTS5 搜索，返回 None 表示需回退 LIKE。"""
        safe_query = self._sanitize_fts5_query(query)
        if not safe_query or safe_query == '""':
            return None
        try:
            rows = self.conn.execute(
                """SELECT a.* FROM articles a
                   JOIN articles_fts fts ON a.id = fts.rowid
                   WHERE articles_fts MATCH ?
                   ORDER BY rank LIMIT ?""",
                (safe_query, limit),
            ).fetchall()
        except Exception:
            return None
        # FTS5 成功但 0 结果（中文分词不匹配）→ 回退 LIKE
        if not rows:
            return None
        return rows

    @staticmethod
    def _sanitize_fts5_query(query: str) -> str:
        """将用户输入转为安全的 FTS5 查询。

        策略：拆词 → 双引号包裹 → AND 连接。
        FTS5 中双引号内的内容被视为字面量，不受特殊语法干扰。
        """
        import re
        # 提取所有单词（中文字符 + 字母数字）
        words = re.findall(r"[一-鿿]|[A-Za-z0-9]+", query)
        if not words:
            # 如果没有任何可搜索的 token，返回一个安全的空匹配模式
            return '""'
        # 双引号包裹每个词，AND 连接
        return " AND ".join(f'"{w}"' for w in words)

    def get_recent(self, hours: int = 24, limit: int = 50) -> list[Article]:
        """获取最近 N 小时的文章。"""
        rows = self.conn.execute(
            """SELECT * FROM articles
               WHERE fetched_at >= datetime('now', ?)
               ORDER BY published DESC NULLS LAST, fetched_at DESC
               LIMIT ?""",
            (f"-{hours} hours", limit),
        ).fetchall()
        return [self._row_to_article(r) for r in rows]

    def get_articles_since(self, since: str, limit: int = 200) -> list[Article]:
        """获取 fetched_at >= since（UTC 字符串）的文章，用于日报增量窗口。

        与 digests.created_at 同格式（SQLite CURRENT_TIMESTAMP），
        保证"上次日报之后新增"的文章被选入，避免两份日报重复。
        """
        rows = self.conn.execute(
            """SELECT * FROM articles
               WHERE fetched_at >= ?
               ORDER BY published DESC NULLS LAST, fetched_at DESC
               LIMIT ?""",
            (since, limit),
        ).fetchall()
        return [self._row_to_article(r) for r in rows]

    @staticmethod
    def _build_where_clause(conditions: list[str], params: list) -> str:
        """安全地构建 WHERE 子句。

        conditions 中的占位符必须使用 ? 参数化，对应的值在 params 中。
        永远不要将用户输入直接拼接到 conditions 中。
        """
        if not conditions:
            return "", params
        return "WHERE " + " AND ".join(conditions), params

    def get_topic_article_counts(self, topics: list[str]) -> dict[str, int]:
        """统计每个主题词匹配的文章数。

        匹配逻辑：主题词出现在 title / keywords / content_text 任一字段中。
        """
        counts = {}
        for topic in topics:
            pattern = f"%{topic}%"
            row = self.conn.execute(
                """SELECT COUNT(*) FROM articles
                   WHERE title LIKE ? OR keywords LIKE ? OR content_text LIKE ?""",
                (pattern, pattern, pattern),
            ).fetchone()
            counts[topic] = row[0] if row else 0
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
        """分页查询文章，支持按来源、分类、天数、主题词过滤。SQL 层分页。

        Returns:
            (articles, total_count)
        """
        conditions = []
        params = []

        if source:
            conditions.append("source = ?")
            params.append(source)
        if category:
            conditions.append("category = ?")
            params.append(category)
        if days and days > 0:
            conditions.append("fetched_at >= datetime('now', ?)")
            params.append(f"-{days} days")
        if topic:
            pattern = f"%{topic}%"
            conditions.append(
                "(title LIKE ? OR keywords LIKE ? OR content_text LIKE ?)"
            )
            params.extend([pattern, pattern, pattern])

        where_clause, where_params = self._build_where_clause(conditions, params)

        # 总数
        total = self.conn.execute(
            f"SELECT COUNT(*) FROM articles {where_clause}", where_params
        ).fetchone()[0]

        # 分页数据
        offset = (page - 1) * page_size
        rows = self.conn.execute(
            f"""SELECT * FROM articles {where_clause}
               ORDER BY published DESC NULLS LAST, fetched_at DESC
               LIMIT ? OFFSET ?""",
            where_params + [page_size, offset],
        ).fetchall()

        return [self._row_to_article(r) for r in rows], total

    def search_paginated(
        self, query: str, page: int = 1, page_size: int = 20
    ) -> tuple[list[Article], int]:
        """分页全文搜索 — FTS5 优先，失败或零结果时回退 LIKE。

        Returns:
            (articles, total_count)
        """
        # 先尝试 FTS5
        safe_query = self._sanitize_fts5_query(query)
        offset = (page - 1) * page_size

        if safe_query and safe_query != '""':
            try:
                total_row = self.conn.execute(
                    """SELECT COUNT(*) FROM articles a
                       JOIN articles_fts fts ON a.id = fts.rowid
                       WHERE articles_fts MATCH ?""",
                    (safe_query,),
                ).fetchone()
                total = total_row[0] if total_row else 0

                if total > 0:
                    rows = self.conn.execute(
                        """SELECT a.* FROM articles a
                           JOIN articles_fts fts ON a.id = fts.rowid
                           WHERE articles_fts MATCH ?
                           ORDER BY rank LIMIT ? OFFSET ?""",
                        (safe_query, page_size, offset),
                    ).fetchall()
                    return [self._row_to_article(r) for r in rows], total
            except Exception:
                pass  # FTS5 失败 → 回退 LIKE

        # FTS5 不可用 / 失败 / 零结果 → LIKE
        like = f"%{query}%"
        total = self.conn.execute(
            """SELECT COUNT(*) FROM articles
               WHERE title LIKE ? OR content_text LIKE ?""",
            (like, like),
        ).fetchone()[0]
        rows = self.conn.execute(
            """SELECT * FROM articles
               WHERE title LIKE ? OR content_text LIKE ?
               ORDER BY fetched_at DESC LIMIT ? OFFSET ?""",
            (like, like, page_size, offset),
        ).fetchall()

        return [self._row_to_article(r) for r in rows], total

    def get_all_urls_and_fingerprints(self) -> tuple[list[str], list[str]]:
        """获取所有已存储的 URL 和指纹，用于初始化去重器。"""
        rows = self.conn.execute(
            "SELECT url, fingerprint FROM articles WHERE fingerprint != ''"
        ).fetchall()
        urls = [r["url"] for r in rows]
        fps = [r["fingerprint"] for r in rows]
        return urls, fps

    @staticmethod
    def _row_to_article(row: sqlite3.Row) -> Article:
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


class DigestRepository:
    """日报数据访问。"""

    def __init__(self, conn: Optional[sqlite3.Connection] = None):
        self._conn = conn

    @property
    def conn(self) -> sqlite3.Connection:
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

    def save(self, digest: Digest, article_ids: list[int]) -> int:
        cursor = self.conn.execute(
            """INSERT INTO digests (title, period_start, period_end, summary)
               VALUES (?, ?, ?, ?)""",
            (digest.title, digest.period_start, digest.period_end, digest.summary),
        )
        digest_id = cursor.lastrowid
        for aid in article_ids:
            self.conn.execute(
                "INSERT OR IGNORE INTO digest_articles (digest_id, article_id) VALUES (?, ?)",
                (digest_id, aid),
            )
        self.conn.commit()
        return digest_id

    def get_last_created_at(self) -> Optional[str]:
        """最近一次日报的创建时刻（UTC 字符串）；从未发过返回 None。

        用于日报增量窗口：取上次发送之后新增的文章，避免两份日报重复。
        """
        row = self.conn.execute(
            "SELECT created_at FROM digests ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
        return row["created_at"] if row else None


class SourceStateRepository:
    """数据源状态跟踪。"""

    def __init__(self, conn: Optional[sqlite3.Connection] = None):
        self._conn = conn

    @property
    def conn(self) -> sqlite3.Connection:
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

    def get_cursor(self, source_name: str) -> Optional[str]:
        row = self.conn.execute(
            "SELECT last_cursor FROM source_states WHERE source_name = ?",
            (source_name,),
        ).fetchone()
        return row["last_cursor"] if row else None

    def update_cursor(self, source_name: str, cursor: str):
        self.conn.execute(
            """INSERT INTO source_states (source_name, last_cursor, last_fetched_at)
               VALUES (?, ?, CURRENT_TIMESTAMP)
               ON CONFLICT(source_name) DO UPDATE SET
               last_cursor = ?, last_fetched_at = CURRENT_TIMESTAMP""",
            (source_name, cursor, cursor),
        )
        self.conn.commit()

    def record_error(self, source_name: str, error: str):
        self.conn.execute(
            """INSERT INTO source_states (source_name, last_error, error_count, last_fetched_at)
               VALUES (?, ?, 1, CURRENT_TIMESTAMP)
               ON CONFLICT(source_name) DO UPDATE SET
               last_error = ?, error_count = error_count + 1, last_fetched_at = CURRENT_TIMESTAMP""",
            (source_name, error, error),
        )
        self.conn.commit()
