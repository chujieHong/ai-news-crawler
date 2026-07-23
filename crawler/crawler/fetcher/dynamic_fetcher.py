"""动态网页抓取器 — 使用 Playwright + 浏览器渲染 JS 后抓取。"""

import os

from playwright.sync_api import sync_playwright

from crawler.constants import DEFAULT_USER_AGENT
from crawler.fetcher.base import BaseFetcher
from crawler.storage.models import Article, CrawlSource


class DynamicFetcher(BaseFetcher):
    """使用 Playwright 驱动浏览器抓取需要 JS 渲染的页面。

    浏览器渠道通过 BROWSER_CHANNEL 环境变量配置（默认 msedge），
    设置为空字符串则使用 Playwright 内置 Chromium。
    """

    def __init__(self, timeout: int = 30000):
        self.timeout = timeout
        self.browser_channel = os.getenv("BROWSER_CHANNEL", "msedge") or None

    def fetch(self, source: CrawlSource) -> list[Article]:
        """打开页面，等待加载完成，返回 HTML。"""
        html = self._fetch_dynamic(source.url, source.selectors)

        return [
            Article(
                source=source.name,
                url=source.url,
                title="",
                content_text="",
                content_html=html,
                category=source.category,
            )
        ]

    def _fetch_dynamic(self, url: str, selectors: dict | None = None) -> str:
        """启动无头浏览器，获取渲染后的 HTML。"""
        launch_kwargs = {"headless": True}
        if self.browser_channel:
            launch_kwargs["channel"] = self.browser_channel

        with sync_playwright() as p:
            browser = p.chromium.launch(**launch_kwargs)
            page = browser.new_page()
            page.set_extra_http_headers({"User-Agent": DEFAULT_USER_AGENT})

            try:
                page.goto(url, wait_until="networkidle", timeout=self.timeout)

                # 如果指定了等待选择器，等待该元素出现
                if selectors and "article" in selectors:
                    try:
                        page.wait_for_selector(selectors["article"], timeout=10000)
                    except Exception:
                        pass  # 超时不阻塞，继续获取整体内容

                html = page.content()
                return html

            finally:
                browser.close()
