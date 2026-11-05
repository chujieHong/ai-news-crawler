"""FastAPI 应用 — 为前端提供 REST API。"""

import os
import hmac
import logging
import threading
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, Optional, Literal
from pydantic import BaseModel, ConfigDict, StrictBool

from fastapi import FastAPI, HTTPException, Query, Depends, Request, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

logger = logging.getLogger(__name__)

from crawler.storage.database import initialize_db
from crawler.scheduler.manager import SchedulerManager
from crawler.storage.repository import ArticleRepository

security = HTTPBearer(auto_error=False)

# CORS 白名单（默认允许本地开发）
_CORS_ORIGINS = os.getenv(
    "CORS_ORIGINS",
    "http://localhost:3000,http://localhost:5173,http://127.0.0.1:3000,http://127.0.0.1:5173",
).split(",")


def get_repo():
    """FastAPI 依赖：创建 ArticleRepository，请求结束后关闭连接。"""
    repo = ArticleRepository()
    try:
        yield repo
    finally:
        repo.close()


async def verify_token(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
):
    """API Token 鉴权。

    - 配置了 API_TOKEN 环境变量时：必须提供 Bearer Token
    - 未配置时：仅允许本地回环地址访问（127.0.0.1 / ::1）
    """
    if (
        os.getenv("APP_ENV") == "production"
        and request.url.scheme != "https"
        and request.client
        and request.client.host not in ("127.0.0.1", "::1", "localhost")
    ):
        raise HTTPException(status_code=426, detail="生产服务必须通过 HTTPS 访问")
    expected = os.getenv("API_TOKEN", "")
    if expected:
        if not credentials or not hmac.compare_digest(
            credentials.credentials, expected
        ):
            raise HTTPException(status_code=401, detail="Invalid API Token")
    else:
        # 无 Token 配置时，只允许本地回环访问
        client_host = request.client.host if request.client else ""
        if client_host not in ("127.0.0.1", "::1", "localhost"):
            raise HTTPException(
                status_code=403,
                detail="API 未配置访问令牌，仅允许本地访问。请设置 API_TOKEN 环境变量。",
            )
    return True


# 全局调度器引用（供 API 端点控制）
_scheduler: Optional[SchedulerManager] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _scheduler
    if os.getenv("APP_ENV") == "production" and not os.getenv("API_TOKEN"):
        raise RuntimeError("生产环境必须设置 API_TOKEN")
    from crawler.constants import DATA_DIR
    from crawler.scheduler.lease import scheduler_lease
    from crawler.storage.database import get_connection, close_connection

    with scheduler_lease(DATA_DIR / "scheduler.lock"):
        initialize_db()
        conn = get_connection()
        conn.execute(
            """UPDATE crawl_runs SET status='failed', finished_at=CURRENT_TIMESTAMP,
                     error_code='interrupted', error_message='上次进程退出时任务未完成'
                     WHERE status='running'"""
        )
        conn.commit()
        close_connection()
        _scheduler = SchedulerManager()
        _scheduler.start()
        try:
            yield
        finally:
            _scheduler.stop()
            _scheduler = None


app = FastAPI(
    title="AI News Monitor API",
    description="AI 资讯爬虫系统数据接口，供前端展示使用",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_CORS_ORIGINS,
    allow_methods=["GET", "POST", "DELETE", "PUT"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.get("/healthz")
def liveness():
    return {"status": "ok"}


@app.get("/api/v1/articles", dependencies=[Depends(verify_token)])
def list_articles(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    source: Optional[str] = None,
    category: Optional[str] = None,
    days: Optional[int] = None,
    topic: Optional[str] = None,
    view: Literal["all", "saved", "unread", "later", "hidden", "processing"] = "all",
    repo: ArticleRepository = Depends(get_repo),
):
    """获取文章列表，支持 SQL 层分页和过滤。"""
    articles, total = repo.list_articles(
        page=page,
        page_size=page_size,
        source=source or "",
        category=category or "",
        days=days or 0,
        topic=topic or "",
        view=view,
    )
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [_article_to_dict(a) for a in articles],
    }


@app.get("/api/v1/articles/search", dependencies=[Depends(verify_token)])
def search_articles(
    q: str = Query(..., min_length=1),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    source: str = "",
    topic: str = "",
    view: Literal["all", "saved", "unread", "later", "hidden", "processing"] = "all",
    repo: ArticleRepository = Depends(get_repo),
):
    """全文搜索文章（FTS5 + SQL 层分页）。"""
    results, total = repo.search_paginated(
        q, page=page, page_size=page_size, source=source, topic=topic, view=view
    )
    return {
        "total": total,
        "query": q,
        "page": page,
        "page_size": page_size,
        "items": [_article_to_dict(a) for a in results],
    }


@app.get("/api/v1/articles/topics", dependencies=[Depends(verify_token)])
def list_article_topics(repo: ArticleRepository = Depends(get_repo)):
    """按拼音首字母分组返回主题词及文章计数，供前端侧边栏使用。

    Returns:
        {"groups": [{"letter": "J", "topics": [{"topic": "绝区零", "count": 9}]}, ...]}
    """
    if not _scheduler:
        raise HTTPException(status_code=503, detail="调度器未初始化")
    from crawler.api.pinyin_utils import get_first_letter

    topics = _scheduler.get_topics()
    if not topics:
        return {"groups": []}

    counts = repo.get_topic_article_counts(topics)

    # 按首字母分组
    groups_dict: dict[str, list[dict]] = {}
    for topic in topics:
        letter = get_first_letter(topic)
        groups_dict.setdefault(letter, []).append(
            {"topic": topic, "count": counts.get(topic, 0)}
        )

    # 排序: A-Z → #
    def _sort_key(item: tuple[str, list]) -> tuple:
        letter = item[0]
        if letter == "#":
            return (1, "")
        return (0, letter)

    sorted_groups = sorted(groups_dict.items(), key=_sort_key)

    return {
        "groups": [
            {"letter": letter, "topics": topics_list}
            for letter, topics_list in sorted_groups
        ]
    }


@app.get("/api/v1/articles/{article_id}", dependencies=[Depends(verify_token)])
def get_article(article_id: int, repo: ArticleRepository = Depends(get_repo)):
    """获取单篇文章详情（O(1) 主键查找）。"""
    article = repo.get_by_id(article_id)
    if not article:
        raise HTTPException(status_code=404, detail="文章不存在")
    return _article_to_dict(article, full=True)


# ---- 文章删除端点 ----


@app.delete("/api/v1/articles/{article_id}", dependencies=[Depends(verify_token)])
def delete_article(article_id: int, repo: ArticleRepository = Depends(get_repo)):
    """删除单篇文章。"""
    ok = repo.delete_by_id(article_id)
    if not ok:
        raise HTTPException(status_code=404, detail="文章不存在")
    return {"deleted": article_id, "message": f"文章 #{article_id} 已删除"}


@app.post("/api/v1/articles/batch-delete", dependencies=[Depends(verify_token)])
async def batch_delete_articles(
    request: Request, repo: ArticleRepository = Depends(get_repo)
):
    """批量删除文章。Body: {"ids": [1, 2, 3]}"""
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="请求体不是有效的 JSON")
    ids = body.get("ids") if isinstance(body, dict) else None
    if not isinstance(ids, list) or not ids:
        raise HTTPException(status_code=400, detail="需要提供 ids 列表")
    count = repo.delete_by_ids(ids)
    return {"deleted": count, "message": f"已删除 {count} 篇文章"}


@app.delete(
    "/api/v1/articles/by-topic/{topic:path}", dependencies=[Depends(verify_token)]
)
def delete_articles_by_topic(topic: str, repo: ArticleRepository = Depends(get_repo)):
    """删除匹配某个主题词的全部文章。"""
    count = repo.delete_by_topic(topic)
    return {"deleted": count, "message": f"主题「{topic}」: 已删除 {count} 篇文章"}


@app.get("/api/v1/sources", dependencies=[Depends(verify_token)])
def list_sources():
    """获取数据源列表。"""
    if not _scheduler:
        raise HTTPException(status_code=503, detail="调度器未初始化")
    return {"sources": _scheduler.get_sources()}


@app.post("/api/v1/sources", dependencies=[Depends(verify_token)])
async def add_source(request: Request):
    """添加一个数据源，更新后调度器立即生效。"""
    if not _scheduler:
        raise HTTPException(status_code=503, detail="调度器未初始化")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="请求体不是有效的 JSON")
    source = body.get("source") if isinstance(body, dict) else None
    if not isinstance(source, dict):
        raise HTTPException(
            status_code=400, detail='请求体格式错误，需要 {"source": {...}}'
        )
    try:
        sources = _scheduler.add_source(source)
        return {
            "sources": sources,
            "message": f"数据源「{source.get('name', '')}」已添加",
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.delete("/api/v1/sources/{name}", dependencies=[Depends(verify_token)])
def remove_source(name: str):
    """移除一个数据源，更新后调度器立即生效。"""
    if not _scheduler:
        raise HTTPException(status_code=503, detail="调度器未初始化")
    try:
        sources = _scheduler.remove_source(name)
        return {"sources": sources, "message": f"数据源「{name}」已移除"}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.put("/api/v1/sources/{name}/filter", dependencies=[Depends(verify_token)])
async def update_source_filter(name: str, request: Request):
    """保存数据源的播放量/点赞/投币/收藏筛选区间（抓取时按区间过滤）。"""
    if not _scheduler:
        raise HTTPException(status_code=503, detail="调度器未初始化")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="请求体不是有效的 JSON")
    flt = body.get("filter") if isinstance(body, dict) else None
    if not isinstance(flt, dict):
        raise HTTPException(
            status_code=400, detail='请求体格式错误，需要 {"filter": {...}}'
        )
    # 校验结构：键限四个指标，值为 {"min": int|None, "max": int|None}
    allowed = {"play", "like", "coin", "favorite"}
    cleaned = {}
    for key, bounds in flt.items():
        if key not in allowed:
            raise HTTPException(status_code=400, detail=f"不支持的指标: {key}")
        if not isinstance(bounds, dict):
            raise HTTPException(status_code=400, detail=f"指标「{key}」需为对象")
        entry = {}
        for f in ("min", "max"):
            v = bounds.get(f)
            if v is None:
                entry[f] = None
            elif isinstance(v, int) and not isinstance(v, bool) and v >= 0:
                entry[f] = v
            else:
                raise HTTPException(
                    status_code=400, detail=f"「{key}.{f}」需为非负整数或 null"
                )
        cleaned[key] = entry
    try:
        sources = _scheduler.update_source_filter(name, cleaned)
        return {"sources": sources, "message": f"数据源「{name}」筛选已保存"}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.get("/api/v1/stats", dependencies=[Depends(verify_token)])
def get_stats(repo: ArticleRepository = Depends(get_repo)):
    """获取统计信息。"""
    total = repo.conn.execute(
        "SELECT COUNT(*) FROM articles WHERE processing_state='accepted'"
    ).fetchone()[0]
    today = repo.conn.execute(
        "SELECT COUNT(*) FROM articles WHERE processing_state='accepted' AND date(fetched_at, 'localtime') = date('now', 'localtime')"
    ).fetchone()[0]
    sources = repo.conn.execute(
        "SELECT source, COUNT(*) as cnt FROM articles WHERE processing_state='accepted' GROUP BY source ORDER BY cnt DESC"
    ).fetchall()

    return {
        "total_articles": total,
        "today_articles": today,
        "sources": [{"name": s["source"], "count": s["cnt"]} for s in sources],
    }


# 手动抓取互斥锁：防止连点并发重复抓取
_manual_crawl_lock = threading.Lock()


@app.post("/api/v1/crawl/run", dependencies=[Depends(verify_token)])
def trigger_crawl():
    """触发一次手动抓取（复用全局 pipeline，防止并发重复抓取）。"""
    if not _scheduler:
        raise HTTPException(status_code=503, detail="调度器未初始化")
    if not _manual_crawl_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="已有抓取任务在运行中")

    def _run():
        try:
            count = _scheduler.pipeline.run_all(trigger="api")
            logger.info(f"手动抓取完成: {count} 篇")
        except Exception as e:
            logger.error(f"手动抓取失败: {e}")
        finally:
            _manual_crawl_lock.release()

    threading.Thread(target=_run, daemon=True).start()
    return {"status": "started", "message": "抓取任务已启动"}


@app.get("/api/v1/scheduler/status", dependencies=[Depends(verify_token)])
def get_scheduler_status():
    """获取调度器状态（运行中/已暂停）。"""
    if not _scheduler:
        return {"running": False, "paused": False}
    return {
        "running": _scheduler.scheduler.running,
        "paused": _scheduler.is_paused,
    }


@app.post("/api/v1/scheduler/toggle", dependencies=[Depends(verify_token)])
def toggle_scheduler():
    """切换调度器暂停/恢复状态。"""
    if not _scheduler:
        raise HTTPException(status_code=503, detail="调度器未初始化")
    if _scheduler.is_paused:
        _scheduler.resume()
        return {"paused": False, "message": "自动抓取已恢复"}
    else:
        _scheduler.pause()
        return {"paused": True, "message": "自动抓取已暂停"}


@app.get("/api/v1/settings/crawl-interval", dependencies=[Depends(verify_token)])
def get_crawl_interval():
    """获取全局爬取间隔（分钟）；未设置返回 null。"""
    if not _scheduler:
        raise HTTPException(status_code=503, detail="调度器未初始化")
    return {"minutes": _scheduler.get_crawl_interval()}


@app.put("/api/v1/settings/crawl-interval", dependencies=[Depends(verify_token)])
async def set_crawl_interval(request: Request):
    """设置全局爬取间隔（分钟），对所有启用源立即生效。"""
    if not _scheduler:
        raise HTTPException(status_code=503, detail="调度器未初始化")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="请求体不是有效的 JSON")
    minutes = body.get("minutes") if isinstance(body, dict) else None
    if not isinstance(minutes, int) or isinstance(minutes, bool) or minutes < 1:
        raise HTTPException(status_code=400, detail="minutes 必须是 ≥1 的整数（分钟）")
    minutes = _scheduler.set_crawl_interval(minutes)
    return {"minutes": minutes, "message": f"爬取间隔已设为 {minutes} 分钟"}


@app.get("/api/v1/topics", dependencies=[Depends(verify_token)])
def list_topics():
    """获取所有主题词。"""
    if not _scheduler:
        raise HTTPException(status_code=503, detail="调度器未初始化")
    return {"topics": _scheduler.get_topics()}


@app.post("/api/v1/topics", dependencies=[Depends(verify_token)])
def add_topic(topic: str = Body(..., embed=True)):
    """添加一个主题词，更新后立即生效。"""
    if not _scheduler:
        raise HTTPException(status_code=503, detail="调度器未初始化")
    topic = topic.strip()
    if not topic:
        raise HTTPException(status_code=400, detail="主题词不能为空")
    topics = _scheduler.add_topic(topic)
    return {"topics": topics, "message": f"主题词「{topic}」已添加"}


@app.delete("/api/v1/topics/{topic}", dependencies=[Depends(verify_token)])
def remove_topic(topic: str):
    """移除一个主题词，更新后立即生效。"""
    if not _scheduler:
        raise HTTPException(status_code=503, detail="调度器未初始化")
    topics = _scheduler.remove_topic(topic)
    return {"topics": topics, "message": f"主题词「{topic}」已移除"}


class ReadingPreferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_read: Optional[StrictBool] = None
    is_saved: Optional[StrictBool] = None
    feedback: Optional[Literal["", "later", "not_interested"]] = None


@app.put(
    "/api/v1/articles/{article_id}/preferences", dependencies=[Depends(verify_token)]
)
def update_preferences(
    article_id: int,
    preferences: ReadingPreferences,
    repo: ArticleRepository = Depends(get_repo),
):
    changes = preferences.model_dump(exclude_none=True)
    if not changes:
        raise HTTPException(400, "请至少指定一个阅读偏好")
    if not repo.set_preferences(article_id, changes):
        raise HTTPException(404, "资讯不存在")
    return _article_to_dict(repo.get_by_id(article_id), full=True)


@app.post("/api/v1/articles/{article_id}/retry", dependencies=[Depends(verify_token)])
def retry_article(article_id: int, repo: ArticleRepository = Depends(get_repo)):
    if not repo.retry_processing(article_id):
        raise HTTPException(404, "资讯不存在")
    return {"status": "pending", "message": "已加入处理队列，下次抓取时重新处理"}


@app.get("/api/v1/health", dependencies=[Depends(verify_token)])
def health(repo: ArticleRepository = Depends(get_repo)):
    from crawler.config import load_sources
    from crawler.storage.repository import CrawlRunsRepository

    runs = CrawlRunsRepository(conn=repo.conn)
    sources = []
    summaries = runs.get_summary_per_source(24)
    for source in load_sources():
        name = source["name"]
        last = runs.get_last_run(name)
        last_good = repo.conn.execute(
            "SELECT MAX(finished_at) FROM crawl_runs WHERE source_name=? AND status='success'",
            (name,),
        ).fetchone()[0]
        last_new = repo.conn.execute(
            "SELECT MAX(finished_at) FROM crawl_runs WHERE source_name=? AND articles_new>0",
            (name,),
        ).fetchone()[0]
        pending = repo.conn.execute(
            "SELECT COUNT(*) FROM articles WHERE source=? AND processing_state IN ('pending','failed')",
            (name,),
        ).fetchone()[0]
        exhausted = repo.conn.execute(
            "SELECT COUNT(*) FROM articles WHERE source=? AND processing_attempts>=3 AND (processing_state='failed' OR summary_status='failed')",
            (name,),
        ).fetchone()[0]
        details = (
            dict(
                repo.conn.execute(
                    "SELECT * FROM crawl_runs WHERE id=?", (last.id,)
                ).fetchone()
            )
            if last
            else None
        )
        sources.append(
            {
                "name": name,
                "enabled": source.get("enabled", True),
                "last_run": details,
                "last_success_at": last_good,
                "last_new_at": last_new,
                "pending": pending,
                "retry_exhausted": exhausted,
                "summary_24h": summaries.get(name, {}),
            }
        )
    quality = dict(
        repo.conn.execute(
            """SELECT COUNT(*) total,
        SUM(summary_status='ready') summarized,
        SUM(summary_status IN ('invalid','failed')) needs_review,
        SUM(processing_state='pending') pending,
        SUM(processing_state='failed') failed FROM articles"""
        ).fetchone()
    )
    return {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "scheduler": {
            "running": bool(_scheduler and _scheduler.scheduler.running),
            "paused": bool(_scheduler and _scheduler.is_paused),
        },
        "sources": sources,
        "quality": quality,
    }


def _article_to_dict(article, full: bool = False) -> dict:
    """将 Article 模型转为 JSON 字典。"""
    d = {
        "id": article.id,
        "source": article.source,
        "title": article.title,
        "url": article.url,
        "author": article.author,
        "published": article.published.isoformat() if article.published else None,
        "fetched_at": _to_local_iso(article.fetched_at),
        "summary": article.summary if article.summary_status == "ready" else None,
        "summary_status": article.summary_status,
        "summary_label": "简介摘要" if article.content_kind == "video" else "内容摘要",
        "summary_error": (
            "摘要生成失败，可稍后重试" if article.summary_status == "failed" else ""
        ),
        "content_kind": article.content_kind,
        "thumbnail": (
            article.thumbnail
            if article.thumbnail.startswith(("https://", "http://", "//"))
            else ""
        ),
        "duration": article.duration,
        "stats": article.stats or {},
        "is_read": article.is_read,
        "is_saved": article.is_saved,
        "feedback": article.feedback,
        "processing_state": article.processing_state,
        "processing_attempts": article.processing_attempts,
        "keywords": article.keywords,
        "relevance_score": article.relevance_score,
        "category": article.category,
    }
    if full:
        d["content_text"] = article.content_text
    return d


def _to_local_iso(dt) -> Optional[str]:
    """DB 存的 fetched_at 是 UTC naive，转服务器本地时区 ISO（带偏移）便于前端展示。"""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone().isoformat()
