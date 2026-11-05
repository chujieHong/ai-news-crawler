"""Pydantic 数据模型，贯穿整个流水线的数据结构定义。"""

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class SourceType(str, Enum):
    """数据源类型。"""

    RSS = "rss"
    WEB = "web"
    DYNAMIC = "dynamic"
    API = "api"


class ArticleStatus(str, Enum):
    """文章处理状态。"""

    NEW = "new"
    SUMMARIZED = "summarized"
    SENT = "sent"
    FAILED = "failed"


class RunStatus(str, Enum):
    """单轮抓取结果。"""

    RUNNING = "running"  # 抓取中（pipeline 入口插入的占位行）
    SUCCESS = "success"  # 抓到新文章
    PARTIAL = "partial"  # 执行结束但部分处理失败
    FAILED = "failed"  # 抓取或处理阶段异常


class CrawlSource(BaseModel):
    """单个抓取源配置。"""

    name: str  # 唯一标识符
    type: SourceType  # 源类型
    url: str  # 源地址
    schedule: str = "0 */6 * * *"  # cron 表达式，默认每6小时
    category: str = "general"  # 分类：行业动态/学术前沿/竞品动态等
    enabled: bool = True
    weight: int = 1  # 优先级权重
    selectors: Optional[dict] = None  # CSS 选择器（web/dynamic 类型用）
    api_params: Optional[dict] = None  # API 参数（api 类型用）

    @field_validator("url")
    @classmethod
    def validate_source_url(cls, value):
        from crawler.fetcher.network_policy import validate_url

        validate_url(value)
        return value

    @field_validator("schedule")
    @classmethod
    def validate_schedule(cls, value):
        from apscheduler.triggers.cron import CronTrigger

        CronTrigger.from_crontab(value)
        return value

    @field_validator("api_params")
    @classmethod
    def validate_api_params(cls, value):
        from crawler.fetcher.network_policy import validate_url

        for key in ("warmup_url", "related_api", "tags_api", "item_url_template"):
            if value and value.get(key):
                validate_url(value[key].replace("{aid}", "1").replace("{id}", "1"))
        return value


class Article(BaseModel):
    """标准化文章对象，所有处理阶段共用此模型。"""

    id: Optional[int] = None
    source: str  # 来源名称
    url: str  # 规范 URL（去重键）
    title: str
    author: Optional[str] = None
    published: Optional[datetime] = None
    fetched_at: datetime = Field(default_factory=datetime.now)
    content_text: str  # 清洗后的纯文本
    content_html: Optional[str] = None
    summary: Optional[str] = None  # LLM 生成的摘要
    keywords: list[str] = Field(default_factory=list)
    relevance_score: Optional[float] = None  # LLM 相关性评分 (0.0-1.0)
    category: str = "general"
    status: ArticleStatus = ArticleStatus.NEW
    fingerprint: str = ""  # 内容指纹（SimHash），用于近似去重
    language: str = "zh"
    stats: Optional[dict] = (
        None  # B 站视频热度指标 {"play","like","coin","favorite"}（不入库，仅过滤用）
    )
    content_kind: str = "text"
    thumbnail: str = ""
    duration: str = ""
    summary_status: str = "pending"
    summary_error: str = ""
    processing_state: str = "pending"
    processing_error: str = ""
    processing_attempts: int = 0
    retry_at: Optional[datetime] = None
    is_read: bool = False
    is_saved: bool = False
    feedback: str = ""


class DigestSection(BaseModel):
    """日报分组（按主题词划分）— 仅用于渲染，不入库。"""

    title: str  # 分组标题（主题词，未命中组为「其他」）
    articles: list[Article] = Field(default_factory=list)


class Digest(BaseModel):
    """资讯日报/汇总。"""

    id: Optional[int] = None
    title: str = ""
    created_at: datetime = Field(default_factory=datetime.now)
    period_start: datetime
    period_end: datetime
    articles: list[Article] = Field(default_factory=list)
    summary: Optional[str] = None  # LLM 生成的日报综述
    sent: bool = False
    sections: list[DigestSection] = Field(
        default_factory=list
    )  # 按主题分组（渲染用，不入库）


class ApiKey(BaseModel):
    """API 鉴权密钥（供未来前端使用）。"""

    id: Optional[int] = None
    key: str
    name: str
    enabled: bool = True
    created_at: datetime = Field(default_factory=datetime.now)


class CrawlRun(BaseModel):
    """单轮抓取记录。健康面板的最小可观测单元。"""

    id: Optional[int] = None
    source_name: str
    started_at: datetime
    finished_at: Optional[datetime] = None
    status: RunStatus = RunStatus.RUNNING
    articles_new: int = 0
    articles_dup: int = 0
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    duration_ms: Optional[int] = None
    trigger: str = "scheduled"  # scheduled | manual | api


class ErrorCode:
    """统一错误码分类（写入 crawl_runs.error_code）。"""

    TIMEOUT = "timeout"
    CONNECTION = "connection"
    HTTP_4XX = "http_4xx"
    HTTP_5XX = "http_5xx"
    BIZ_RISK = "biz_-412"  # B 站风控限流
    BIZ_FORBIDDEN = "biz_-403"  # B 站权限/封禁
    BIZ_OTHER = "biz_other"  # B 站其他业务 code
    PARSE = "parse"
    LLM = "llm"
    DB = "db"
    UNSUPPORTED = "unsupported"
    UNKNOWN = "unknown"
