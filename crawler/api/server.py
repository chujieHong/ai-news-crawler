"""FastAPI 应用 — 为未来前端提供 REST API。"""

import os
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, Query, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from crawler.storage.database import initialize_db
from crawler.storage.repository import ArticleRepository

security = HTTPBearer(auto_error=False)


def verify_token(credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)):
    """API Token 鉴权（可选，配置了 API_TOKEN 才启用）。"""
    expected = os.getenv("API_TOKEN", "")
    if not expected:
        return True  # 未配置 Token 则不鉴权
    if not credentials or credentials.credentials != expected:
        raise HTTPException(status_code=401, detail="Invalid API Token")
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
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/v1/articles", dependencies=[Depends(verify_token)])
def list_articles(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    source: Optional[str] = None,
    category: Optional[str] = None,
    days: Optional[int] = None,
):
    """获取文章列表，支持分页、过滤。"""
    repo = ArticleRepository()
    if days:
        articles = repo.get_recent(hours=days * 24, limit=page_size)
    else:
        articles = repo.get_recent(hours=168, limit=page_size)

    # 过滤
    if source:
        articles = [a for a in articles if a.source == source]
    if category:
        articles = [a for a in articles if a.category == category]

    total = len(articles)
    start = (page - 1) * page_size
    items = articles[start:start + page_size]

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [_article_to_dict(a) for a in items],
    }


@app.get("/api/v1/articles/{article_id}", dependencies=[Depends(verify_token)])
def get_article(article_id: int):
    """获取单篇文章详情。"""
    repo = ArticleRepository()
    articles = repo.get_recent(hours=24 * 30, limit=1000)
    for a in articles:
        if a.id == article_id:
            return _article_to_dict(a, full=True)
    raise HTTPException(status_code=404, detail="文章不存在")


@app.get("/api/v1/articles/search", dependencies=[Depends(verify_token)])
def search_articles(
    q: str = Query(..., min_length=1),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """全文搜索文章。"""
    repo = ArticleRepository()
    results = repo.search(q, limit=page_size)
    total = len(results)
    start = (page - 1) * page_size
    items = results[start:start + page_size]

    return {
        "total": total,
        "query": q,
        "page": page,
        "page_size": page_size,
        "items": [_article_to_dict(a) for a in items],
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
    """触发一次手动抓取。"""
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
