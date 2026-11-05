"""SQLite 数据库连接与表结构管理。"""

import sqlite3
import threading
from pathlib import Path
from typing import Optional

from crawler.constants import DATABASE_PATH

# 线程本地连接缓存：每个线程一个独立 sqlite 连接。
# APScheduler 多线程调度 + API 线程池会并发访问同一仓库实例，若共享单连接
# （check_same_thread=False）会产生 "error return without exception set"、
# "database is locked" 等竞态，且被 pipeline 的宽泛 except 静默吞掉（丢文章）。
_thread_local = threading.local()

# 建表 SQL
CREATE_TABLES = """
CREATE TABLE IF NOT EXISTS articles (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    source          TEXT NOT NULL,
    url             TEXT NOT NULL UNIQUE,
    title           TEXT NOT NULL DEFAULT '',
    author          TEXT,
    published       TIMESTAMP,
    fetched_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    content_text    TEXT NOT NULL DEFAULT '',
    content_html    TEXT,
    summary         TEXT,
    keywords        TEXT DEFAULT '',
    relevance_score REAL,
    category        TEXT DEFAULT 'general',
    status          TEXT DEFAULT 'new',
    fingerprint     TEXT DEFAULT '',
    language        TEXT DEFAULT 'zh'
);

CREATE INDEX IF NOT EXISTS idx_articles_url ON articles(url);
CREATE INDEX IF NOT EXISTS idx_articles_source ON articles(source);
CREATE INDEX IF NOT EXISTS idx_articles_status ON articles(status);
CREATE INDEX IF NOT EXISTS idx_articles_published ON articles(published);
CREATE INDEX IF NOT EXISTS idx_articles_fetched_at ON articles(fetched_at);

-- FTS5 全文搜索支持（为前端准备）
CREATE VIRTUAL TABLE IF NOT EXISTS articles_fts USING fts5(
    title, content_text, summary,
    content='articles',
    content_rowid='id'
);

-- 触发器：保持 FTS 索引与 articles 表同步
CREATE TRIGGER IF NOT EXISTS articles_ai AFTER INSERT ON articles BEGIN
    INSERT INTO articles_fts(rowid, title, content_text, summary)
    VALUES (new.id, new.title, new.content_text, new.summary);
END;

CREATE TRIGGER IF NOT EXISTS articles_ad AFTER DELETE ON articles BEGIN
    INSERT INTO articles_fts(articles_fts, rowid, title, content_text, summary)
    VALUES ('delete', old.id, old.title, old.content_text, old.summary);
END;

CREATE TRIGGER IF NOT EXISTS articles_au AFTER UPDATE ON articles BEGIN
    INSERT INTO articles_fts(articles_fts, rowid, title, content_text, summary)
    VALUES ('delete', old.id, old.title, old.content_text, old.summary);
    INSERT INTO articles_fts(rowid, title, content_text, summary)
    VALUES (new.id, new.title, new.content_text, new.summary);
END;

-- Digest 表
CREATE TABLE IF NOT EXISTS digests (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    title           TEXT DEFAULT '',
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    period_start    TIMESTAMP,
    period_end      TIMESTAMP,
    summary         TEXT,
    sent            INTEGER DEFAULT 0
);

-- Digest-文章关联表
CREATE TABLE IF NOT EXISTS digest_articles (
    digest_id       INTEGER REFERENCES digests(id),
    article_id      INTEGER REFERENCES articles(id),
    PRIMARY KEY (digest_id, article_id)
);

-- API 鉴权密钥（供未来前端使用）
CREATE TABLE IF NOT EXISTS api_keys (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    key             TEXT NOT NULL UNIQUE,
    name            TEXT NOT NULL,
    enabled         INTEGER DEFAULT 1,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 数据源状态表
CREATE TABLE IF NOT EXISTS source_states (
    source_name     TEXT PRIMARY KEY,
    last_cursor     TEXT,
    last_fetched_at TIMESTAMP,
    article_count   INTEGER DEFAULT 0,
    error_count     INTEGER DEFAULT 0,
    last_error      TEXT
);

-- 单轮抓取记录（健康面板地基，每轮抓取入口/出口各写一行）
CREATE TABLE IF NOT EXISTS crawl_runs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    source_name   TEXT    NOT NULL,
    started_at    TIMESTAMP NOT NULL,
    finished_at   TIMESTAMP,
    status        TEXT    NOT NULL,    -- running | success | failed | partial
    articles_new  INTEGER DEFAULT 0,
    articles_dup  INTEGER DEFAULT 0,
    error_code    TEXT,                -- -412 / -403 / timeout / parse / llm / db / unknown
    error_message TEXT,                -- 截断 500 字
    duration_ms   INTEGER,
    trigger       TEXT DEFAULT 'scheduled'  -- scheduled | manual | api
);
CREATE INDEX IF NOT EXISTS idx_runs_source_time ON crawl_runs(source_name, started_at DESC);
CREATE INDEX IF NOT EXISTS idx_runs_status     ON crawl_runs(status, started_at DESC);
CREATE INDEX IF NOT EXISTS idx_runs_started_at ON crawl_runs(started_at DESC);
"""


def get_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    """获取当前线程的数据库连接（按路径缓存，每线程一个），确保表已创建。"""
    path = str(db_path or DATABASE_PATH)
    conns = getattr(_thread_local, "conns", None)
    if conns is None:
        conns = {}
        _thread_local.conns = conns
    conn = conns.get(path)
    if conn is None:
        conn = sqlite3.connect(path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conns[path] = conn
    return conn


def close_connection() -> None:
    """关闭并移除当前线程缓存的所有数据库连接（线程退出/仓库 close 时调用）。"""
    conns = getattr(_thread_local, "conns", None)
    if conns is None:
        return
    for conn in conns.values():
        try:
            conn.close()
        except Exception:
            pass
    _thread_local.conns = None


def initialize_db(conn: Optional[sqlite3.Connection] = None):
    """初始化数据库表结构。"""
    should_close = conn is None
    conn = conn or get_connection()

    try:
        conn.executescript(CREATE_TABLES)
        _migrate(conn)
        conn.commit()
    finally:
        if should_close:
            close_connection()


def _migrate(conn: sqlite3.Connection) -> None:
    """Additive, idempotent migration. Existing articles stay visible."""
    columns = {row[1] for row in conn.execute("PRAGMA table_info(articles)")}
    additions = {
        "content_kind": "TEXT NOT NULL DEFAULT 'text'",
        "thumbnail": "TEXT NOT NULL DEFAULT ''",
        "duration": "TEXT NOT NULL DEFAULT ''",
        "stats": "TEXT NOT NULL DEFAULT '{}'",
        "summary_status": "TEXT NOT NULL DEFAULT 'pending'",
        "summary_error": "TEXT NOT NULL DEFAULT ''",
        "processing_state": "TEXT NOT NULL DEFAULT 'accepted'",
        "processing_error": "TEXT NOT NULL DEFAULT ''",
        "processing_attempts": "INTEGER NOT NULL DEFAULT 0",
        "retry_at": "TIMESTAMP",
        "is_read": "INTEGER NOT NULL DEFAULT 0",
        "is_saved": "INTEGER NOT NULL DEFAULT 0",
        "feedback": "TEXT NOT NULL DEFAULT ''",
    }
    for name, definition in additions.items():
        if name not in columns:
            conn.execute(f"ALTER TABLE articles ADD COLUMN {name} {definition}")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_articles_processing ON articles(processing_state, retry_at)"
    )
    if "summary_status" not in columns:
        from crawler.content_quality import summary_status
        from crawler.filter.deduplicator import Deduplicator

        for row in conn.execute(
            "SELECT id, url, summary, content_text, fingerprint FROM articles"
        ).fetchall():
            fp = Deduplicator._compute_simhash(row[3])
            conn.execute(
                "UPDATE articles SET summary_status=?, content_kind=?, fingerprint=? WHERE id=?",
                (
                    summary_status(row[2], row[3]),
                    "video" if "bilibili.com/video/" in row[1] else "text",
                    row[4] or (f"{fp:016x}" if fp is not None else ""),
                    row[0],
                ),
            )
    run_columns = {row[1] for row in conn.execute("PRAGMA table_info(crawl_runs)")}
    for name in (
        "articles_fetched",
        "articles_filtered",
        "articles_rejected",
        "articles_pending",
        "summary_failed",
    ):
        if name not in run_columns:
            conn.execute(
                f"ALTER TABLE crawl_runs ADD COLUMN {name} INTEGER NOT NULL DEFAULT 0"
            )
    conn.execute(
        """UPDATE crawl_runs SET status='success'
                 WHERE status='partial' AND articles_new=0 AND error_code IS NULL"""
    )
