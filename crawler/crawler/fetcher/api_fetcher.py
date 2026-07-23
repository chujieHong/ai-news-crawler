"""JSON API 接口抓取器 — 轮询 RESTful API 获取数据。

支持标准 RESTful API（HackerNews 等）以及嵌套数据结构的 API（如 B站）：
- 通过 api_params.data_path 指定嵌套路径（如 "data.result"）
- 通过 api_params.item_fields 映射自定义字段名
"""

import httpx
from datetime import datetime
from typing import Optional

from crawler.constants import DEFAULT_USER_AGENT
from crawler.fetcher.base import BaseFetcher
from crawler.fetcher.proxy import ProxyManager
from crawler.storage.models import Article, CrawlSource


class ApiFetcher(BaseFetcher):
    """通用 JSON API 轮询器，适用于 HackerNews、B站、Dev.to 等 API。"""

    def __init__(self, timeout: int = 30, proxy_manager: Optional[ProxyManager] = None):
        self.timeout = timeout
        self.proxy_manager = proxy_manager

    def fetch(self, source: CrawlSource) -> list[Article]:
        params = source.api_params or {}
        data = self._call_api(source.url, params)

        # 支持嵌套路径提取: api_params.data_path = "data.result"
        data_path = params.get("data_path", "")
        if data_path and isinstance(data, dict):
            for key in data_path.split("."):
                data = data.get(key, {}) if isinstance(data, dict) else data
            if data is None:
                data = []

        if isinstance(data, list):
            max_items = params.get("max_items", 30)
            item_template = params.get("item_url_template", "")

            if item_template:
                # 模式 A: 列表中每项是 ID，需逐个请求详情（如 HackerNews）
                articles = []
                items = data[:max_items]
                for item_id in items:
                    item_url = item_template.replace("{id}", str(item_id))
                    item_data = self._call_api(item_url, {})
                    article = self._parse_item(item_data, source)
                    if article:
                        articles.append(article)
                return articles
            else:
                # 模式 B: 列表中每项已是完整数据（如 B站搜索结果）
                articles = []
                for item in data[:max_items]:
                    article = self._parse_item(item, source)
                    if article:
                        articles.append(article)
                return articles

        elif isinstance(data, dict):
            # 如果是单个对象，尝试直接解析
            article = self._parse_item(data, source)
            return [article] if article else []

        return []

    def _call_api(self, url: str, params: dict) -> dict | list:
        """调用 API 并解析 JSON 响应。"""
        headers = {
            "User-Agent": DEFAULT_USER_AGENT,
        }
        # 允许 api_params.headers 覆盖/追加自定义请求头（如 Referer）
        custom_headers = params.get("headers", {})
        if isinstance(custom_headers, dict):
            headers.update(custom_headers)

        # 代理支持
        client_kwargs = {"timeout": self.timeout, "follow_redirects": True}
        proxy = self.proxy_manager.get_proxy() if self.proxy_manager else None
        if proxy:
            client_kwargs["proxies"] = {"all://": proxy}

        with httpx.Client(**client_kwargs) as client:
            resp = client.get(url, headers=headers, params=params.get("query_params"))
            resp.raise_for_status()
            if proxy:
                self.proxy_manager.report_success(proxy)
            return resp.json()

    def _parse_item(self, item: dict, source: CrawlSource) -> Article | None:
        """将 API 返回的 JSON 对象转换为 Article。"""
        title = (item.get("title") or item.get("name") or item.get("question")
                 or item.get("video_title") or "")
        if not title:
            return None

        url = (item.get("url") or item.get("link") or item.get("html_url")
               or item.get("arcurl") or item.get("short_link") or "")
        # B站链接相对路径处理
        if url and not url.startswith("http"):
            if url.startswith("//"):
                url = "https:" + url
            elif url.startswith("/"):
                # 从 source.url 提取域名
                from urllib.parse import urlparse
                base = urlparse(source.url)
                url = f"{base.scheme}://{base.netloc}{url}"

        content = (item.get("text") or item.get("body") or item.get("description")
                   or item.get("desc") or item.get("content") or "")
        author = (item.get("by") or item.get("user") or item.get("author")
                  or item.get("owner", {}).get("name") or None)

        published = None
        for key in ("time", "created_at", "created", "published_at",
                    "date", "pubdate", "ctime", "uploadtime"):
            val = item.get(key)
            if val:
                try:
                    if isinstance(val, (int, float)):
                        published = datetime.fromtimestamp(val)
                    elif isinstance(val, str):
                        published = datetime.fromisoformat(val.replace("Z", "+00:00"))
                    break
                except (ValueError, TypeError, OSError):
                    continue

        return Article(
            source=source.name,
            url=url,
            title=title.strip(),
            author=author,
            published=published,
            content_text=str(content),
            category=source.category,
        )
