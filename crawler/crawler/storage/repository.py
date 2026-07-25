"""数据访问层 — Article、Digest、Source 的 CRUD 操作。"""

import json
import sqlite3
from datetime import datetime
from typing import Optional

from crawler.storage.database import get_connection
from crawler.storage.models import Article, ArticleStatus, Digest


class ArticleRepository:
    """文章数据访问。"""

    def __init__(self, conn: Optional[sqlite3.Connection] = None):
        self._conn = conn

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = get_connection()
        return self._conn

    def close(self):
        """显式关闭数据库连接。"""
        if self._conn is not None:
            try:
                self._conn.close()
            except Exception:
                pass
            self._conn = None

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

    def search(self, query: str, limit: int = 20) -> list[Article]:
        """全文搜索（使用 FTS5）。

        对用户输入做安全转义，防止 FTS5 特殊字符（如 \", *, AND, OR）
        被误解析为查询语法导致报错。
        """
        safe_query = self._sanitize_fts5_query(query)
        try:
            rows = self.conn.execute(
                """SELECT a.* FROM articles a
                   JOIN articles_fts fts ON a.id = fts.rowid
                   WHERE articles_fts MATCH ?
                   ORDER BY rank LIMIT ?""",
                (safe_query, limit),
            ).fetchall()
        except Exception:
            # FTS5 查询失败时退化为 LIKE 搜索
            like_pattern = f"%{query}%"
            rows = self.conn.execute(
                """SELECT * FROM articles
                   WHERE title LIKE ? OR content_text LIKE ?
                   ORDER BY fetched_at DESC LIMIT ?""",
                (like_pattern, like_pattern, limit),
            ).fetchall()
        return [self._row_to_article(r) for r in rows]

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

    @staticmethod
    def _build_where_clause(conditions: list[str], params: list) -> str:
        """安全地构建 WHERE 子句。

        conditions 中的占位符必须使用 ? 参数化，对应的值在 params 中。
        永远不要将用户输入直接拼接到 conditions 中。
        """
        if not conditions:
            return "", params
        return "WHERE " + " AND ".join(conditions), params

    def list_articles(
        self,
        page: int = 1,
        page_size: int = 20,
        source: str = "",
        category: str = "",
        days: int = 0,
    ) -> tuple[list[Article], int]:
        """分页查询文章，支持按来源、分类、天数过滤。SQL 层分页。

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
        """分页全文搜索。

        Returns:
            (articles, total_count)
        """
        safe_query = self._sanitize_fts5_query(query)
        offset = (page - 1) * page_size

        try:
            total_row = self.conn.execute(
                """SELECT COUNT(*) FROM articles a
                   JOIN articles_fts fts ON a.id = fts.rowid
                   WHERE articles_fts MATCH ?""",
                (safe_query,),
            ).fetchone()
            total = total_row[0] if total_row else 0

            rows = self.conn.execute(
                """SELECT a.* FROM articles a
                   JOIN articles_fts fts ON a.id = fts.rowid
                   WHERE articles_fts MATCH ?
                   ORDER BY rank LIMIT ? OFFSET ?""",
                (safe_query, page_size, offset),
            ).fetchall()
        except Exception:
            # FTS5 查询失败回退 LIKE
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
        if self._conn is None:
            self._conn = get_connection()
        return self._conn

    def close(self):
        """显式关闭数据库连接。"""
        if self._conn is not None:
            try:
                self._conn.close()
            except Exception:
                pass
            self._conn = None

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


class SourceStateRepository:
    """数据源状态跟踪。"""

    def __init__(self, conn: Optional[sqlite3.Connection] = None):
        self._conn = conn

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = get_connection()
        return self._conn

    def close(self):
        """显式关闭数据库连接。"""
        if self._conn is not None:
            try:
                self._conn.close()
            except Exception:
                pass
            self._conn = None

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
