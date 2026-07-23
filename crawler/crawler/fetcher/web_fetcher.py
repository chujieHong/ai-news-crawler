"""静态网页抓取器 — 使用 httpx 获取 HTML。"""

import time

import httpx

from crawler.constants import DEFAULT_USER_AGENT
from crawler.fetcher.base import BaseFetcher
from crawler.storage.models import Article, CrawlSource


class WebFetcher(BaseFetcher):
    """抓取静态网页，返回原始 HTML 供 Parser 处理。"""

    def __init__(self, timeout: int = 30, max_retries: int = 3, user_agent: str = DEFAULT_USER_AGENT):
        self.timeout = timeout
        self.max_retries = max_retries
        # 复用 Client 以获得连接池优势
        self._client = httpx.Client(
            timeout=timeout,
            follow_redirects=True,
            headers={"User-Agent": user_agent},
        )

    def fetch(self, source: CrawlSource) -> list[Article]:
        """抓取网页并返回 Article 列表（仅含原始内容，需要 Parser 进一步处理）。"""
        html = self._fetch_url(source.url)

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
        """执行 HTTP GET 请求并返回响应文本（指数退避重试）。"""
        last_exc = None

        for attempt in range(self.max_retries):
            try:
                resp = self._client.get(url)
                resp.raise_for_status()
                return resp.text
            except httpx.HTTPStatusError as e:
                # 429 / 5xx 才重试，4xx 直接抛
                if e.response.status_code < 500 and e.response.status_code != 429:
                    raise
                last_exc = e
            except Exception as e:
                last_exc = e

            if attempt < self.max_retries - 1:
                time.sleep(2 ** attempt)  # 指数退避: 1s, 2s, 4s

        raise RuntimeError(f"抓取失败 ({self.max_retries} 次重试后): {last_exc}")

    def close(self):
        """释放 HTTP 客户端连接池。"""
        self._client.close()
