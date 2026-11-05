"""数据访问层 — Article、Digest、Source 的 CRUD 操作。"""

import json
import sqlite3
from datetime import datetime
from typing import Optional

from crawler.storage.database import close_connection, get_connection
from crawler.storage.models import Article, ArticleStatus, CrawlRun, Digest, RunStatus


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
        """Persist the candidate once; repeated fetches never change first-seen time."""
        from crawler.filter.deduplicator import Deduplicator

        fp = Deduplicator._compute_simhash(article.content_text)
        article.fingerprint = f"{fp:016x}" if fp is not None else ""
        try:
            self.conn.execute(
                """INSERT INTO articles
                (source,url,title,author,published,content_text,content_html,category,status,
                 fingerprint,language,content_kind,thumbnail,duration,stats,processing_state,
                 summary_status)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(url) DO NOTHING""",
                (
                    article.source,
                    article.url,
                    article.title,
                    article.author,
                    article.published,
                    article.content_text,
                    article.content_html,
                    article.category,
                    article.status.value,
                    article.fingerprint,
                    article.language,
                    article.content_kind,
                    article.thumbnail,
                    article.duration,
                    json.dumps(article.stats or {}),
                    article.processing_state,
                    article.summary_status,
                ),
            )
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        return self.conn.execute(
            "SELECT id FROM articles WHERE url=?", (article.url,)
        ).fetchone()[0]

    def get_retryable(self, source: str, limit: int = 50) -> list[Article]:
        rows = self.conn.execute(
            """SELECT * FROM articles WHERE source=? AND processing_attempts < 3
            AND (processing_state IN ('pending','failed')
                 OR (processing_state='accepted' AND summary_status='failed'))
            AND (retry_at IS NULL OR retry_at <= CURRENT_TIMESTAMP)
            ORDER BY fetched_at,id LIMIT ?""",
            (source, limit),
        ).fetchall()
        return [self._row_to_article(row) for row in rows]

    def finish_processing(
        self, article: Article, error: str = "", rejected: bool = False
    ):
        state = "failed" if error else "rejected" if rejected else "accepted"
        retry = bool(error or article.summary_status == "failed")
        with self.conn:
            self.conn.execute(
                """UPDATE articles SET summary=?,summary_status=?,summary_error=?,
                relevance_score=?,keywords=?,status=?,processing_state=?,processing_error=?,
                processing_attempts=processing_attempts+1,
                retry_at=CASE WHEN ? THEN datetime('now','+5 minutes') ELSE NULL END WHERE id=?""",
                (
                    article.summary or "",
                    article.summary_status,
                    article.summary_error[:500],
                    article.relevance_score,
                    json.dumps(article.keywords, ensure_ascii=False),
                    "summarized" if article.summary_status == "ready" else "new",
                    state,
                    error[:500],
                    int(retry),
                    article.id,
                ),
            )
        article.processing_state = state

    def retry_processing(self, article_id: int) -> bool:
        with self.conn:
            return (
                self.conn.execute(
                    """UPDATE articles SET processing_attempts=0,retry_at=NULL,
                summary_status='pending',processing_state='pending',processing_error=''
                WHERE id=?""",
                    (article_id,),
                ).rowcount
                > 0
            )

    def set_preferences(self, article_id: int, changes: dict) -> bool:
        allowed = {"is_saved", "is_read", "feedback"}
        if not changes or not set(changes).issubset(allowed):
            raise ValueError("无效的阅读偏好字段")
        assignments = ",".join(f"{key}=?" for key in changes)
        with self.conn:
            return (
                self.conn.execute(
                    f"UPDATE articles SET {assignments} WHERE id=?",
                    [*changes.values(), article_id],
                ).rowcount
                > 0
            )

    def update_summary(
        self,
        article_id: int,
        summary: str,
        keywords: list[str],
        relevance_score: float,
        status: str = "summarized",
    ):
        """更新文章摘要、关键词、相关性评分。"""
        self.conn.execute(
            """UPDATE articles SET summary = ?, keywords = ?, relevance_score = ?, status = ?, summary_status='ready', processing_state='accepted'
               WHERE id = ?""",
            (
                summary,
                json.dumps(keywords, ensure_ascii=False),
                relevance_score,
                status,
                article_id,
            ),
        )
        self.conn.commit()

    def update_status(self, article_id: int, status: str):
        self.conn.execute(
            "UPDATE articles SET status = ? WHERE id = ?", (status, article_id)
        )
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

    def _delete_where(self, where: str, params: tuple | list) -> int:
        # Remove only associations; digest summaries/history remain intact.
        with self.conn:
            self.conn.execute(
                f"DELETE FROM digest_articles WHERE article_id IN (SELECT id FROM articles WHERE {where})",
                params,
            )
            return self.conn.execute(
                f"DELETE FROM articles WHERE {where}", params
            ).rowcount

    def delete_by_id(self, article_id: int) -> bool:
        return self._delete_where("id=?", (article_id,)) > 0

    def delete_by_ids(self, ids: list[int]) -> int:
        if not ids:
            return 0
        return self._delete_where("id IN (" + ",".join("?" for _ in ids) + ")", ids)

    def delete_by_topic(self, topic: str) -> int:
        pattern = f"%{topic}%"
        return self._delete_where(
            "(title LIKE ? OR keywords LIKE ? OR content_text LIKE ?)",
            (pattern, pattern, pattern),
        )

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
               WHERE processing_state='accepted' AND fetched_at >= datetime('now', ?)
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
               WHERE processing_state='accepted' AND fetched_at >= ?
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
                   WHERE processing_state='accepted' AND (title LIKE ? OR keywords LIKE ? OR content_text LIKE ?)""",
                (pattern, pattern, pattern),
            ).fetchone()
            counts[topic] = row[0] if row else 0
        return counts

    @staticmethod
    def _filters(source="", category="", days=0, topic="", view="all", prefix=""):
        conditions = [
            (
                f"({prefix}processing_state IN ('pending','failed') OR ({prefix}processing_state='accepted' AND {prefix}summary_status='failed'))"
                if view == "processing"
                else f"{prefix}processing_state='accepted'"
            )
        ]
        params = []
        for key, value in (("source", source), ("category", category)):
            if value:
                conditions.append(f"{prefix}{key}=?")
                params.append(value)
        if days:
            conditions.append(f"{prefix}fetched_at >= datetime('now', ?)")
            params.append(f"-{days} days")
        if topic:
            conditions.append(
                f"({prefix}title LIKE ? OR {prefix}keywords LIKE ? OR {prefix}content_text LIKE ?)"
            )
            params.extend([f"%{topic}%"] * 3)
        if view == "hidden":
            conditions.append(f"{prefix}feedback='not_interested'")
        else:
            conditions.append(f"{prefix}feedback != 'not_interested'")
        if view == "saved":
            conditions.append(f"{prefix}is_saved=1")
        if view == "unread":
            conditions.append(f"{prefix}is_read=0")
        if view == "later":
            conditions.append(f"{prefix}feedback='later'")
        return conditions, params

    def list_articles(
        self, page=1, page_size=20, source="", category="", days=0, topic="", view="all"
    ):
        conditions, params = self._filters(source, category, days, topic, view)
        where = " AND ".join(conditions)
        total = self.conn.execute(
            f"SELECT COUNT(*) FROM articles WHERE {where}", params
        ).fetchone()[0]
        rows = self.conn.execute(
            f"""SELECT * FROM articles WHERE {where}
            ORDER BY fetched_at DESC,id DESC LIMIT ? OFFSET ?""",
            params + [page_size, (page - 1) * page_size],
        ).fetchall()
        return [self._row_to_article(row) for row in rows], total

    def search_paginated(
        self, query, page=1, page_size=20, source="", topic="", view="all"
    ):
        import re

        conditions, params = self._filters(
            source=source, topic=topic, view=view, prefix="a."
        )
        safe = self._sanitize_fts5_query(query)
        offset = (page - 1) * page_size
        if safe != '""' and not re.search(r"[\u4e00-\u9fff]", query):
            try:
                where = " AND ".join(conditions + ["articles_fts MATCH ?"])
                table = "articles a JOIN articles_fts ON a.id=articles_fts.rowid"
                total = self.conn.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE {where}", params + [safe]
                ).fetchone()[0]
                if total:
                    rows = self.conn.execute(
                        f"SELECT a.* FROM {table} WHERE {where} ORDER BY rank LIMIT ? OFFSET ?",
                        params + [safe, page_size, offset],
                    ).fetchall()
                    return [self._row_to_article(row) for row in rows], total
            except sqlite3.OperationalError:
                pass
        where = " AND ".join(
            conditions
            + [
                "(a.title LIKE ? OR a.content_text LIKE ? OR (a.summary_status='ready' AND a.summary LIKE ?))"
            ]
        )
        params.extend([f"%{query}%"] * 3)
        total = self.conn.execute(
            f"SELECT COUNT(*) FROM articles a WHERE {where}", params
        ).fetchone()[0]
        rows = self.conn.execute(
            f"SELECT a.* FROM articles a WHERE {where} ORDER BY a.fetched_at DESC,a.id DESC LIMIT ? OFFSET ?",
            params + [page_size, offset],
        ).fetchall()
        return [self._row_to_article(row) for row in rows], total

    def get_all_urls_and_fingerprints(self):
        rows = self.conn.execute(
            "SELECT url,CASE WHEN content_kind='text' THEN fingerprint ELSE '' END AS fingerprint FROM articles WHERE processing_state IN ('accepted','rejected')"
        ).fetchall()
        return [row["url"] for row in rows], [
            row["fingerprint"] for row in rows if row["fingerprint"]
        ]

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
            summary=row["summary"] if row["summary_status"] == "ready" else None,
            keywords=json.loads(row["keywords"]) if row["keywords"] else [],
            relevance_score=row["relevance_score"],
            category=row["category"],
            status=ArticleStatus(row["status"]) if row["status"] else ArticleStatus.NEW,
            fingerprint=row["fingerprint"] or "",
            language=row["language"] or "zh",
            content_kind=row["content_kind"],
            thumbnail=row["thumbnail"],
            duration=row["duration"],
            stats=json.loads(row["stats"] or "{}"),
            summary_status=row["summary_status"],
            summary_error=row["summary_error"],
            processing_state=row["processing_state"],
            processing_error=row["processing_error"],
            processing_attempts=row["processing_attempts"],
            retry_at=row["retry_at"],
            is_read=bool(row["is_read"]),
            is_saved=bool(row["is_saved"]),
            feedback=row["feedback"],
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


class CrawlRunsRepository:
    """单轮抓取记录（健康面板地基）。

    每轮抓取入口插入一行 status='running'，出口 UPDATE 填充 status /
    articles_new / duration_ms / error_code 等。失败时同时调
    SourceStateRepository.record_error 让源级累计也更新。
    """

    def __init__(self, conn: Optional[sqlite3.Connection] = None):
        self._conn = conn
        self._source_state_repo = SourceStateRepository(conn=conn)

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is not None:
            return self._conn
        return get_connection()

    def close(self):
        if self._conn is not None:
            try:
                self._conn.close()
            except Exception:
                pass
            self._conn = None
            return
        close_connection()
        # 不关 source_state_repo — 共享线程本地连接

    def start_run(self, source_name: str, trigger: str = "scheduled") -> int:
        """插入一行 running 记录，返回 run_id。"""
        cursor = self.conn.execute(
            """INSERT INTO crawl_runs (source_name, started_at, status, trigger)
               VALUES (?, CURRENT_TIMESTAMP, ?, ?)""",
            (source_name, RunStatus.RUNNING.value, trigger),
        )
        self.conn.commit()
        return cursor.lastrowid

    def finish_success(
        self,
        run_id: int,
        articles_new: int,
        articles_dup: int = 0,
        duration_ms: int = 0,
    ) -> None:
        """成功检查但零新增也是 success；partial 专用于部分失败。"""
        status = RunStatus.SUCCESS
        self.conn.execute(
            """UPDATE crawl_runs
               SET finished_at = CURRENT_TIMESTAMP,
                   status = ?,
                   articles_new = ?,
                   articles_dup = ?,
                   duration_ms = ?
               WHERE id = ?""",
            (status.value, articles_new, articles_dup, duration_ms, run_id),
        )
        self.conn.commit()

    def finish_failed(
        self,
        run_id: int,
        error_code: str,
        error_message: str,
        duration_ms: int = 0,
        source_name: Optional[str] = None,
    ) -> None:
        """标记轮次失败：写错误码 + 错误信息 + 同步累加 source_states.error_count。"""
        truncated = (error_message or "")[:500]
        self.conn.execute(
            """UPDATE crawl_runs
               SET finished_at = CURRENT_TIMESTAMP,
                   status = ?,
                   error_code = ?,
                   error_message = ?,
                   duration_ms = ?
               WHERE id = ?""",
            (RunStatus.FAILED.value, error_code, truncated, duration_ms, run_id),
        )
        # 同步更新 source_states（之前完全没用上的字段）
        if source_name:
            try:
                self._source_state_repo.record_error(
                    source_name, f"[{error_code}] {truncated}"
                )
            except Exception:
                # source_states 写失败不影响主流程
                pass
        self.conn.commit()

    def get_recent(
        self,
        source_name: Optional[str] = None,
        hours: int = 24,
        limit: int = 200,
    ) -> list[CrawlRun]:
        """最近 N 小时的抓取记录，可按源过滤。"""
        if source_name:
            rows = self.conn.execute(
                """SELECT * FROM crawl_runs
                   WHERE source_name = ?
                     AND started_at >= datetime('now', ?)
                   ORDER BY started_at DESC
                   LIMIT ?""",
                (source_name, f"-{hours} hours", limit),
            ).fetchall()
        else:
            rows = self.conn.execute(
                """SELECT * FROM crawl_runs
                   WHERE started_at >= datetime('now', ?)
                   ORDER BY started_at DESC
                   LIMIT ?""",
                (f"-{hours} hours", limit),
            ).fetchall()
        return [self._row_to_run(r) for r in rows]

    def get_last_run(self, source_name: str) -> Optional[CrawlRun]:
        """某源最近一次抓取（任何状态）。"""
        row = self.conn.execute(
            """SELECT * FROM crawl_runs
               WHERE source_name = ?
               ORDER BY started_at DESC LIMIT 1""",
            (source_name,),
        ).fetchone()
        return self._row_to_run(row) if row else None

    def get_summary_per_source(self, hours: int = 24) -> dict[str, dict]:
        """按源聚合 24h 内统计：{name: {runs, success, failed, partial, articles_new, avg_duration_ms}}。"""
        rows = self.conn.execute(
            """SELECT
                 source_name,
                 COUNT(*) AS runs,
                 SUM(CASE WHEN status = 'success' THEN 1 ELSE 0 END) AS success,
                 SUM(CASE WHEN status = 'failed'  THEN 1 ELSE 0 END) AS failed,
                 SUM(CASE WHEN status = 'partial' THEN 1 ELSE 0 END) AS partial,
                 COALESCE(SUM(articles_new), 0) AS articles_new,
                 COALESCE(AVG(duration_ms), 0) AS avg_duration_ms
               FROM crawl_runs
               WHERE started_at >= datetime('now', ?)
               GROUP BY source_name""",
            (f"-{hours} hours",),
        ).fetchall()
        return {
            r["source_name"]: {
                "runs": r["runs"],
                "success": r["success"],
                "failed": r["failed"],
                "partial": r["partial"],
                "articles_new": r["articles_new"],
                "avg_duration_ms": round(r["avg_duration_ms"] or 0, 1),
            }
            for r in rows
        }

    def get_hourly_aggregate(self, hours: int = 24) -> list[dict]:
        """跨源小时聚合（用于趋势图）。"""
        rows = self.conn.execute(
            """SELECT
                 strftime('%Y-%m-%dT%H:00:00', started_at) AS hour,
                 COUNT(*) AS requests,
                 SUM(CASE WHEN status = 'success' THEN 1 ELSE 0 END) AS success,
                 SUM(CASE WHEN status = 'failed'  THEN 1 ELSE 0 END) AS failed,
                 COALESCE(SUM(articles_new), 0) AS articles
               FROM crawl_runs
               WHERE started_at >= datetime('now', ?)
               GROUP BY hour
               ORDER BY hour""",
            (f"-{hours} hours",),
        ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def _row_to_run(row: sqlite3.Row) -> CrawlRun:
        return CrawlRun(
            id=row["id"],
            source_name=row["source_name"],
            started_at=row["started_at"],
            finished_at=row["finished_at"],
            status=RunStatus(row["status"]) if row["status"] else RunStatus.RUNNING,
            articles_new=row["articles_new"] or 0,
            articles_dup=row["articles_dup"] or 0,
            error_code=row["error_code"],
            error_message=row["error_message"],
            duration_ms=row["duration_ms"],
            trigger=row["trigger"] or "scheduled",
        )
