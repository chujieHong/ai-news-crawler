"""静态网页抓取器 — 使用 httpx 获取 HTML。"""

import httpx
from crawler.constants import DEFAULT_USER_AGENT
from crawler.fetcher.base import BaseFetcher
from crawler.storage.models import Article, CrawlSource


class WebFetcher(BaseFetcher):
    """抓取静态网页，返回原始 HTML 供 Parser 处理。"""

    def __init__(self, timeout: int = 30, max_retries: int = 3, user_agent: str = DEFAULT_USER_AGENT):
        self.timeout = timeout
        self.max_retries = max_retries
        self.user_agent = user_agent

    def fetch(self, source: CrawlSource) -> list[Article]:
        """抓取网页并返回 Article 列表（仅含原始内容，需要 Parser 进一步处理）。"""
        html = self._fetch_url(source.url)

        # 对于 web 类型源，先返回一个包含原始 HTML 的待处理条目
        return [
            Article(
                source=source.name,
                url=source.url,
                title="",           # Parser 会提取
                content_text="",    # Parser 会提取
                content_html=html,
                category=source.category,
            )
        ]

    def _fetch_url(self, url: str) -> str:
        """执行 HTTP GET 请求并返回响应文本。"""
        headers = {"User-Agent": self.user_agent}
        last_exc = None

        for attempt in range(self.max_retries):
            try:
                with httpx.Client(timeout=self.timeout, follow_redirects=True) as client:
                    resp = client.get(url, headers=headers)
                    resp.raise_for_status()
                    return resp.text
            except Exception as e:
                last_exc = e
                continue

        raise RuntimeError(f"抓取失败 ({self.max_retries} 次重试后): {last_exc}")
