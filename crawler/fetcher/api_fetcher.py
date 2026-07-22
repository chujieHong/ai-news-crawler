"""JSON API 接口抓取器 — 轮询 RESTful API 获取数据。"""

import httpx
from datetime import datetime

from crawler.constants import DEFAULT_USER_AGENT
from crawler.fetcher.base import BaseFetcher
from crawler.storage.models import Article, CrawlSource


class ApiFetcher(BaseFetcher):
    """通用 JSON API 轮询器，适用于 HackerNews、Dev.to 等 API。"""

    def __init__(self, timeout: int = 30):
        self.timeout = timeout

    def fetch(self, source: CrawlSource) -> list[Article]:
        params = source.api_params or {}
        data = self._call_api(source.url, params)

        if isinstance(data, list):
            # 如果是列表（如 HackerNews topstories），逐个提取
            max_items = params.get("max_items", 30)
            item_template = params.get("item_url_template", "")
            articles = []

            items = data[:max_items]
            for item_id in items:
                if item_template:
                    item_url = item_template.replace("{id}", str(item_id))
                    item_data = self._call_api(item_url, {})
                    article = self._parse_item(item_data, source)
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
        headers = {"User-Agent": DEFAULT_USER_AGENT}
        with httpx.Client(timeout=self.timeout, follow_redirects=True) as client:
            resp = client.get(url, headers=headers, params=params.get("query_params"))
            resp.raise_for_status()
            return resp.json()

    def _parse_item(self, item: dict, source: CrawlSource) -> Article | None:
        """将 API 返回的 JSON 对象转换为 Article。"""
        title = item.get("title") or item.get("name") or item.get("question") or ""
        if not title:
            return None

        url = item.get("url") or item.get("link") or item.get("html_url") or ""
        content = item.get("text") or item.get("body") or item.get("description") or ""
        author = item.get("by") or item.get("user") or item.get("author") or None

        published = None
        for key in ("time", "created_at", "created", "published_at", "date"):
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
