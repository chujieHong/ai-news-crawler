"""SQLite 数据库连接与表结构管理。"""

import sqlite3
from pathlib import Path
from typing import Optional

from crawler.constants import DATABASE_PATH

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
"""


def get_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    """获取数据库连接，确保表已创建。"""
    path = db_path or DATABASE_PATH
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def initialize_db(conn: Optional[sqlite3.Connection] = None):
    """初始化数据库表结构。"""
    should_close = conn is None
    conn = conn or get_connection()

    try:
        conn.executescript(CREATE_TABLES)
        conn.commit()
    finally:
        if should_close:
            conn.close()
