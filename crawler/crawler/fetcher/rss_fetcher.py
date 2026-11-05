"""RSS/Atom 订阅源抓取器。"""

from datetime import datetime
from typing import Optional

import feedparser
import httpx
from crawler.fetcher.network_policy import public_client, safe_get
from bs4 import BeautifulSoup

from crawler.constants import DEFAULT_USER_AGENT
from crawler.fetcher.base import BaseFetcher
from crawler.fetcher.proxy import ProxyManager
from crawler.storage.models import Article, CrawlSource


class RssFetcher(BaseFetcher):
    """抓取 RSS/Atom 订阅源，返回文章列表。"""

    def __init__(self, timeout: int = 30, proxy_manager: Optional[ProxyManager] = None):
        self.timeout = timeout
        self.proxy_manager = proxy_manager
        self._http = public_client(
            timeout=timeout,
            follow_redirects=True,
            headers={"User-Agent": DEFAULT_USER_AGENT},
        )

    def fetch(self, source: CrawlSource) -> list[Article]:
        try:
            proxy = self.proxy_manager.get_proxy() if self.proxy_manager else None
            if proxy:
                with public_client(timeout=self.timeout, proxy=proxy) as proxy_client:
                    resp = safe_get(
                        proxy_client,
                        source.url,
                        headers={"User-Agent": DEFAULT_USER_AGENT},
                    )
            else:
                resp = safe_get(self._http, source.url)
            resp.raise_for_status()
            if proxy and self.proxy_manager:
                self.proxy_manager.report_success(proxy)
            feed = feedparser.parse(resp.content)
        except Exception as e:
            raise RuntimeError(f"RSS 抓取失败: {e}")

        if feed.bozo and not feed.entries:
            error_msg = str(feed.bozo_exception)
            raise RuntimeError(f"RSS 解析失败: {error_msg}")

        articles = []
        for entry in feed.entries:
            try:
                article = self._entry_to_article(entry, source)
                articles.append(article)
            except Exception:
                # 单条解析失败跳过，不影响其他条目
                continue

        return articles

    def _entry_to_article(self, entry: dict, source: CrawlSource) -> Article:
        """将 feedparser 条目转换为 Article 对象。"""
        url = entry.get("link", "")
        title = entry.get("title", "").strip()

        # 取内容（优先取 content，其次 summary）
        content_text = ""
        if hasattr(entry, "content") and entry.content:
            content_text = self._html_to_text(entry.content[0].get("value", ""))
        elif hasattr(entry, "summary") and entry.summary:
            content_text = self._html_to_text(entry.summary)
        elif hasattr(entry, "description") and entry.description:
            content_text = self._html_to_text(entry.description)

        # 解析发布时间
        published = None
        if hasattr(entry, "published_parsed") and entry.published_parsed:
            try:
                published = datetime(*entry.published_parsed[:6])
            except (TypeError, ValueError):
                published = None

        author = None
        if hasattr(entry, "author") and entry.author:
            author = entry.author

        return Article(
            source=source.name,
            url=url,
            title=title,
            author=author,
            published=published,
            content_text=content_text,
            category=source.category,
        )

    def close(self):
        """释放 httpx 连接池。"""
        self._http.close()

    @staticmethod
    def _html_to_text(html: str) -> str:
        """HTML 转纯文本（使用 BS4 处理实体和标签）。"""
        try:
            soup = BeautifulSoup(html, "lxml")
            return soup.get_text(separator=" ", strip=True)
        except Exception:
            # BS4 失败时回退到简单正则
            import re

            text = re.sub(r"<[^>]+>", "", html)
            text = re.sub(r"\s+", " ", text)
            return text.strip()
