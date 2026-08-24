"""Pydantic 数据模型，贯穿整个流水线的数据结构定义。"""

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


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


class CrawlSource(BaseModel):
    """单个抓取源配置。"""
    name: str                         # 唯一标识符
    type: SourceType                  # 源类型
    url: str                          # 源地址
    schedule: str = "*/360 * * * *"   # cron 表达式，默认每6小时
    category: str = "general"         # 分类：行业动态/学术前沿/竞品动态等
    enabled: bool = True
    weight: int = 1                   # 优先级权重
    selectors: Optional[dict] = None  # CSS 选择器（web/dynamic 类型用）
    api_params: Optional[dict] = None # API 参数（api 类型用）


class Article(BaseModel):
    """标准化文章对象，所有处理阶段共用此模型。"""
    id: Optional[int] = None
    source: str                       # 来源名称
    url: str                          # 规范 URL（去重键）
    title: str
    author: Optional[str] = None
    published: Optional[datetime] = None
    fetched_at: datetime = Field(default_factory=datetime.now)
    content_text: str                 # 清洗后的纯文本
    content_html: Optional[str] = None
    summary: Optional[str] = None     # LLM 生成的摘要
    keywords: list[str] = Field(default_factory=list)
    relevance_score: Optional[float] = None  # LLM 相关性评分 (0.0-1.0)
    category: str = "general"
    status: ArticleStatus = ArticleStatus.NEW
    fingerprint: str = ""             # 内容指纹（SimHash），用于近似去重
    language: str = "zh"
    stats: Optional[dict] = None      # B 站视频热度指标 {"play","like","coin","favorite"}（不入库，仅过滤用）


class DigestSection(BaseModel):
    """日报分组（按主题词划分）— 仅用于渲染，不入库。"""
    title: str                       # 分组标题（主题词，未命中组为「其他」）
    articles: list[Article] = Field(default_factory=list)


class Digest(BaseModel):
    """资讯日报/汇总。"""
    id: Optional[int] = None
    title: str = ""
    created_at: datetime = Field(default_factory=datetime.now)
    period_start: datetime
    period_end: datetime
    articles: list[Article] = Field(default_factory=list)
    summary: Optional[str] = None     # LLM 生成的日报综述
    sent: bool = False
    sections: list[DigestSection] = Field(default_factory=list)  # 按主题分组（渲染用，不入库）


class ApiKey(BaseModel):
    """API 鉴权密钥（供未来前端使用）。"""
    id: Optional[int] = None
    key: str
    name: str
    enabled: bool = True
    created_at: datetime = Field(default_factory=datetime.now)
