"""配置加载器：加载 YAML 配置，解析环境变量，验证配置结构。"""

import json
import os
import re
import logging
import tempfile
import threading
from functools import wraps
from pathlib import Path
from typing import Any, Optional

CONFIG_LOCK = threading.RLock()


def synchronized_config(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        with CONFIG_LOCK:
            return function(*args, **kwargs)

    return wrapped


def atomic_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False
        ) as handle:
            temporary = Path(handle.name)
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary and temporary.exists():
            temporary.unlink()


import yaml
from pydantic import BaseModel, Field

from crawler.constants import (
    CONFIG_FILE,
    DATA_DIR,
    DEFAULT_INTERESTS,
    DEFAULT_LLM_CONFIG,
    DEFAULT_USER_AGENT,
    NOTIFICATIONS_FILE,
    SOURCES_FILE,
    SOURCES_RUNTIME_FILE,
    TOPICS_FILE,
    SETTINGS_FILE,
)


class LLMProviderConfig(BaseModel):
    """单个 LLM 提供商的配置。"""

    api_key: str = ""
    base_url: str = ""
    model: str = ""
    max_tokens: int = 2048
    temperature: float = 0.3
    timeout: int = 60


class LLMConfig(BaseModel):
    """LLM 配置，包含多个提供商。"""

    provider_order: list[str] = ["deepseek", "volcengine"]
    deepseek: LLMProviderConfig = LLMProviderConfig(
        base_url="https://api.deepseek.com",
        model="deepseek-chat",
    )
    volcengine: LLMProviderConfig = LLMProviderConfig(
        base_url="https://ark.cn-beijing.volces.com/api/v1",
        model="doubao-seed-2-0-code-preview-260215",
    )


class FilterConfig(BaseModel):
    """过滤配置。"""

    relevance_threshold: float = 0.6
    max_articles_per_run: int = 50
    dedup_method: str = "url_simhash"


class ProxyConfig(BaseModel):
    """代理池配置。"""

    enabled: bool = False
    proxy_list: list[str] = Field(default_factory=list)  # 静态代理列表
    fetch_url: str = ""  # 动态代理API
    test_url: str = "https://httpbin.org/ip"
    test_timeout: int = 5
    blacklist_seconds: int = 60
    max_retries: int = 3
    browser_proxy: str = ""  # Playwright 浏览器代理


class CrawlerConfig(BaseModel):
    """爬虫行为配置。"""

    request_delay: float = 2.0
    user_agent: str = DEFAULT_USER_AGENT
    timeout: int = 30
    max_retries: int = 3
    retry_backoff: float = 5.0
    dynamic_fallback: bool = True
    proxy: ProxyConfig = Field(default_factory=ProxyConfig)


class InterestsConfig(BaseModel):
    """用户兴趣配置。"""

    topics: list[str] = Field(default_factory=list)
    keywords_include: list[str] = Field(default_factory=list)
    keywords_exclude: list[str] = Field(default_factory=list)


class NotificationChannel(BaseModel):
    """单个通知渠道配置。

    使用 model_config extra="allow" 允许 YAML 中的渠道专用字段
    （如 bot_token, chat_id, webhook_url, send_key, secret 等）透传。
    """

    model_config = {"extra": "allow"}

    name: str
    enabled: bool = False
    type: str = "console"


class NotificationsConfig(BaseModel):
    """通知配置。"""

    default_mode: str = "digest"
    digest_schedule: str = "0 9,18 * * *"
    channels: list[NotificationChannel] = Field(default_factory=list)


class MonitorConfig(BaseModel):
    """监控指标配置。"""

    enabled: bool = True
    metrics_file: str = "./data/metrics.json"
    # 保留最近 N 小时的逐小时明细
    retention_hours: int = 168  # 7 天


class Config(BaseModel):
    """应用全局配置。"""

    app_name: str = "AI News Monitor"
    data_dir: str = "./data"
    log_level: str = "INFO"

    crawler: CrawlerConfig = Field(default_factory=CrawlerConfig)
    monitor: MonitorConfig = Field(default_factory=MonitorConfig)
    interests: InterestsConfig = Field(default_factory=InterestsConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    filter: FilterConfig = Field(default_factory=FilterConfig)
    notifications: NotificationsConfig = Field(default_factory=NotificationsConfig)

    @classmethod
    def load(cls) -> "Config":
        """从 YAML 文件加载配置，环境变量覆盖占位符，缺失值使用默认值。

        通知渠道配置同时支持两个来源（优先级 config.yaml > notifications.yaml）：
        1. config.yaml 的 notifications.channels 段
        2. 独立的 notifications.yaml 文件（向后兼容）
        """
        config_data = cls._load_config_file()
        config = cls(**config_data)

        # 如果 config.yaml 中没有 channels，尝试从 notifications.yaml 加载
        if not config.notifications.channels:
            notif_data = cls._load_notifications_file()
            if notif_data and notif_data.get("channels"):
                config.notifications.channels = [
                    NotificationChannel(**ch) for ch in notif_data["channels"]
                ]
            # 也合并 digest_schedule（notifications.yaml 可能覆盖）
            if notif_data and notif_data.get("digest_schedule"):
                config.notifications.digest_schedule = notif_data["digest_schedule"]

        # 从独立的 topics.json 合并运行时主题词（优先于 config.yaml）
        topics = cls._load_runtime_topics()
        if topics is not None:
            config.interests.topics = topics

        # 解析 LLM 中的环境变量占位符 ${VAR_NAME}
        for provider_name in config.llm.provider_order:
            provider = getattr(config.llm, provider_name, None)
            if provider:
                provider.api_key = cls._resolve_env(provider.api_key)
                provider.base_url = cls._resolve_env(provider.base_url)

        # 解析通知渠道中的环境变量
        for channel in config.notifications.channels:
            for field_name in ("bot_token", "webhook_url", "send_key", "secret"):
                if hasattr(channel, field_name):
                    value = getattr(channel, field_name)
                    setattr(channel, field_name, cls._resolve_env(value))

        return config

    @classmethod
    def _load_config_file(cls) -> dict[str, Any]:
        """从默认路径加载 YAML 配置文件，文件不存在则返回空字典。"""
        if CONFIG_FILE.exists():
            with open(CONFIG_FILE, encoding="utf-8") as f:
                raw = yaml.safe_load(f) or {}
            return cls._normalize_config(raw)
        return {}

    @staticmethod
    def _normalize_config(raw: dict) -> dict:
        """将 YAML 嵌套结构拍平为 Config 模型所需的格式。"""
        result = {}
        # 顶层字段直接映射
        for key in ("app_name", "data_dir", "log_level"):
            if key in raw.get("app", {}):
                result[key] = raw["app"][key]
        # 子配置映射
        section_map = {
            "crawler": "crawler",
            "interests": "interests",
            "llm": "llm",
            "filter": "filter",
            "notifications": "notifications",
            "monitor": "monitor",
        }
        for target_key, source_key in section_map.items():
            if source_key in raw:
                result[target_key] = raw[source_key]
        return result

    @staticmethod
    def _resolve_env(value: str) -> str:
        """解析字符串中的 ${VAR_NAME} 占位符为环境变量值。"""
        if not value:
            return value

        def _replace(match):
            var_name = match.group(1)
            return os.getenv(var_name, "")

        return re.sub(r"\$\{(\w+)\}", _replace, value)

    @staticmethod
    def _load_notifications_file() -> dict:
        """加载独立的 notifications.yaml 文件（向后兼容）。"""
        from crawler.constants import NOTIFICATIONS_FILE

        if NOTIFICATIONS_FILE.exists():
            with open(NOTIFICATIONS_FILE, encoding="utf-8") as f:
                return yaml.safe_load(f) or {}
        return {}

    @staticmethod
    def save_topics(topics: list[str]) -> None:
        """将主题词列表持久化到 data/topics.json，不修改 config.yaml。"""
        atomic_json(TOPICS_FILE, {"topics": topics})

    @staticmethod
    def load_settings() -> dict:
        """从 data/settings.json 加载运行时设置，文件不存在/异常时返回空字典。"""
        if SETTINGS_FILE.exists():
            try:
                with open(SETTINGS_FILE, encoding="utf-8") as f:
                    data = json.load(f)
                return data if isinstance(data, dict) else {}
            except Exception:
                logger = logging.getLogger(__name__)
                logger.warning("读取 settings.json 失败，使用空设置")
        return {}

    @staticmethod
    def save_settings(settings: dict) -> None:
        """将运行时设置持久化到 data/settings.json，不修改 config.yaml。"""
        atomic_json(SETTINGS_FILE, settings)

    @staticmethod
    def _load_runtime_topics() -> Optional[list[str]]:
        """从 data/topics.json 加载运行时主题词，不存在返回 None。"""
        if TOPICS_FILE.exists():
            try:
                with open(TOPICS_FILE, encoding="utf-8") as f:
                    data = json.load(f)
                return data.get("topics")
            except Exception:
                logger = logging.getLogger(__name__)
                logger.warning("读取 topics.json 失败，使用 config.yaml 默认值")
        return None


def load_sources() -> list[dict]:
    """加载数据源配置，优先使用运行时 sources.json（如果存在）。"""
    # 运行时 sources.json 优先于 sources.yaml
    if SOURCES_RUNTIME_FILE.exists():
        try:
            with open(SOURCES_RUNTIME_FILE, encoding="utf-8") as f:
                data = json.load(f)
            return data.get("sources", [])
        except Exception:
            logger = logging.getLogger(__name__)
            logger.warning("读取 sources.json 失败，回退到 sources.yaml")
    # 回退到 sources.yaml
    if SOURCES_FILE.exists():
        with open(SOURCES_FILE, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        return data.get("sources", [])
    return []


def save_sources(sources: list[dict]) -> None:
    """将数据源列表持久化到 data/sources.json，不修改 sources.yaml。"""
    atomic_json(SOURCES_RUNTIME_FILE, {"sources": sources})


def load_notifications() -> dict:
    """加载通知配置（兼容接口，优先使用 Config.load().notifications）。"""
    import warnings

    warnings.warn(
        "load_notifications() 已弃用，请使用 Config.load().notifications",
        DeprecationWarning,
        stacklevel=2,
    )
    if NOTIFICATIONS_FILE.exists():
        with open(NOTIFICATIONS_FILE, encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {"default_mode": "digest", "channels": []}
