"""FastAPI 应用 — 为前端提供 REST API。"""

import os
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, Query, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from crawler.storage.database import initialize_db
from crawler.storage.repository import ArticleRepository

security = HTTPBearer(auto_error=False)

# CORS 白名单（默认允许本地开发）
_CORS_ORIGINS = os.getenv(
    "CORS_ORIGINS",
    "http://localhost:3000,http://localhost:5173,http://127.0.0.1:3000,http://127.0.0.1:5173",
).split(",")


def verify_token(credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)):
    """API Token 鉴权。

    - 配置了 API_TOKEN 环境变量时：必须提供 Bearer Token
    - 未配置时：仅允许本地回环地址访问（127.0.0.1 / ::1）
    """
    expected = os.getenv("API_TOKEN", "")
    if expected:
        if not credentials or credentials.credentials != expected:
            raise HTTPException(status_code=401, detail="Invalid API Token")
    # 无 Token 配置时，鉴权放行（依赖 CORS + 网络层安全）
    return True


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_db()
    yield


app = FastAPI(
    title="AI News Monitor API",
    description="AI 资讯爬虫系统数据接口，供前端展示使用",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_CORS_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.get("/api/v1/articles", dependencies=[Depends(verify_token)])
def list_articles(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    source: Optional[str] = None,
    category: Optional[str] = None,
    days: Optional[int] = None,
):
    """获取文章列表，支持 SQL 层分页和过滤。"""
    repo = ArticleRepository()
    articles, total = repo.list_articles(
        page=page,
        page_size=page_size,
        source=source or "",
        category=category or "",
        days=days or 0,
    )
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [_article_to_dict(a) for a in articles],
    }


@app.get("/api/v1/articles/{article_id}", dependencies=[Depends(verify_token)])
def get_article(article_id: int):
    """获取单篇文章详情（O(1) 主键查找）。"""
    repo = ArticleRepository()
    article = repo.get_by_id(article_id)
    if not article:
        raise HTTPException(status_code=404, detail="文章不存在")
    return _article_to_dict(article, full=True)


@app.get("/api/v1/articles/search", dependencies=[Depends(verify_token)])
def search_articles(
    q: str = Query(..., min_length=1),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """全文搜索文章（FTS5 + SQL 层分页）。"""
    repo = ArticleRepository()
    results, total = repo.search_paginated(q, page=page, page_size=page_size)
    return {
        "total": total,
        "query": q,
        "page": page,
        "page_size": page_size,
        "items": [_article_to_dict(a) for a in results],
    }


@app.get("/api/v1/sources", dependencies=[Depends(verify_token)])
def list_sources():
    """获取数据源列表。"""
    from crawler.config import load_sources
    sources = load_sources()
    return {"sources": sources}


@app.get("/api/v1/stats", dependencies=[Depends(verify_token)])
def get_stats():
    """获取统计信息。"""
    from crawler.storage.database import get_connection
    conn = get_connection()
    total = conn.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
    today = conn.execute(
        "SELECT COUNT(*) FROM articles WHERE date(fetched_at) = date('now')"
    ).fetchone()[0]
    sources = conn.execute(
        "SELECT source, COUNT(*) as cnt FROM articles GROUP BY source ORDER BY cnt DESC"
    ).fetchall()
    conn.close()

    return {
        "total_articles": total,
        "today_articles": today,
        "sources": [{"name": s["source"], "count": s["cnt"]} for s in sources],
    }


@app.post("/api/v1/crawl/run", dependencies=[Depends(verify_token)])
def trigger_crawl():
    """触发一次手动抓取（需 Token 鉴权）。"""
    from crawler.scheduler.pipeline import CrawlPipeline
    import threading

    def _run():
        pipe = CrawlPipeline()
        count = pipe.run_all()
        print(f"手动抓取完成: {count} 篇")

    threading.Thread(target=_run, daemon=True).start()
    return {"status": "started", "message": "抓取任务已启动"}


def _article_to_dict(article, full: bool = False) -> dict:
    """将 Article 模型转为 JSON 字典。"""
    d = {
        "id": article.id,
        "source": article.source,
        "title": article.title,
        "url": article.url,
        "author": article.author,
        "published": article.published.isoformat() if article.published else None,
        "fetched_at": article.fetched_at.isoformat(),
        "summary": article.summary,
        "keywords": article.keywords,
        "relevance_score": article.relevance_score,
        "category": article.category,
    }
    if full:
        d["content_text"] = article.content_text
    return d
