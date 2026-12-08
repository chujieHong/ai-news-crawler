"""MySQL 数据库连接与表结构管理。"""

import threading
from typing import Optional

import pymysql
from pymysql.connections import Connection
from pymysql.cursors import DictCursor

from crawler.constants import MYSQL_CONFIG

# 线程本地连接缓存：每个线程一个独立 MySQL 连接。
# APScheduler 多线程调度 + FastAPI 线程池会并发访问仓库，
# 每个线程持有独立连接可以避免线程间共用同一个连接导致协议包错乱。
_thread_local = threading.local()

# 建表 SQL（注意：MySQL 的 pymysql 一次 execute 只能执行一条语句，因此拆成列表）
CREATE_TABLE_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS articles (
        id              INT AUTO_INCREMENT PRIMARY KEY,
        source          VARCHAR(100) NOT NULL,
        url             VARCHAR(512) NOT NULL UNIQUE,
        title           VARCHAR(500) NOT NULL DEFAULT '',
        author          VARCHAR(200),
        published       DATETIME NULL,
        fetched_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        content_text    MEDIUMTEXT NOT NULL,
        content_html    MEDIUMTEXT,
        summary         TEXT,
        keywords        TEXT,
        relevance_score DOUBLE,
        category        VARCHAR(100) DEFAULT 'general',
        status          VARCHAR(32) DEFAULT 'new',
        fingerprint     VARCHAR(128) DEFAULT '',
        language        VARCHAR(16) DEFAULT 'zh',
        INDEX idx_articles_source (source),
        INDEX idx_articles_status (status),
        INDEX idx_articles_published (published),
        INDEX idx_articles_fetched_at (fetched_at),
        FULLTEXT INDEX idx_articles_fts (title, content_text, summary) WITH PARSER ngram
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    """
    CREATE TABLE IF NOT EXISTS digests (
        id              INT AUTO_INCREMENT PRIMARY KEY,
        title           VARCHAR(500) DEFAULT '',
        created_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        period_start    DATETIME NULL,
        period_end      DATETIME NULL,
        summary         TEXT,
        sent            TINYINT(1) DEFAULT 0
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    """
    CREATE TABLE IF NOT EXISTS digest_articles (
        digest_id       INT NOT NULL,
        article_id      INT NOT NULL,
        PRIMARY KEY (digest_id, article_id),
        CONSTRAINT fk_da_digest FOREIGN KEY (digest_id) REFERENCES digests(id) ON DELETE CASCADE,
        CONSTRAINT fk_da_article FOREIGN KEY (article_id) REFERENCES articles(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    """
    CREATE TABLE IF NOT EXISTS api_keys (
        id              INT AUTO_INCREMENT PRIMARY KEY,
        `key`           VARCHAR(255) NOT NULL UNIQUE,
        name            VARCHAR(100) NOT NULL,
        enabled         TINYINT(1) DEFAULT 1,
        created_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    """
    CREATE TABLE IF NOT EXISTS source_states (
        source_name     VARCHAR(100) PRIMARY KEY,
        last_cursor     TEXT,
        last_fetched_at DATETIME NULL,
        article_count   INT DEFAULT 0,
        error_count     INT DEFAULT 0,
        last_error      TEXT
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
]


def get_connection() -> Connection:
    """获取当前线程的 MySQL 数据库连接（每线程缓存一个，自动重连）。"""
    conn: Optional[Connection] = getattr(_thread_local, "conn", None)
    if conn is not None:
        try:
            # MySQL 连接长时间空闲会被服务端自动断开，ping(reconnect=True) 会自动重连
            conn.ping(reconnect=True)
            return conn
        except Exception:
            try:
                conn.close()
            except Exception:
                pass
            conn = None

    conn = pymysql.connect(
        host=MYSQL_CONFIG["host"],
        port=MYSQL_CONFIG["port"],
        user=MYSQL_CONFIG["user"],
        password=MYSQL_CONFIG["password"],
        database=MYSQL_CONFIG["database"],
        charset=MYSQL_CONFIG["charset"],
        cursorclass=DictCursor,
        autocommit=False,
    )
    _thread_local.conn = conn
    return conn


def close_connection() -> None:
    """关闭并移除当前线程缓存的数据库连接。"""
    conn: Optional[Connection] = getattr(_thread_local, "conn", None)
    if conn is None:
        return
    try:
        conn.close()
    except Exception:
        pass
    _thread_local.conn = None


def initialize_db(conn: Optional[Connection] = None):
    """初始化 MySQL 数据库表结构。"""
    should_close = conn is None
    conn = conn or get_connection()

    try:
        with conn.cursor() as cursor:
            for stmt in CREATE_TABLE_STATEMENTS:
                cursor.execute(stmt)
        conn.commit()
    finally:
        if should_close:
            close_connection()
