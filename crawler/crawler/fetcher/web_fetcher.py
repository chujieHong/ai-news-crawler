"""静态网页抓取器 — 使用 httpx 获取 HTML。"""

import time
from typing import Optional

import httpx
from crawler.fetcher.network_policy import public_client, safe_get

from crawler.constants import DEFAULT_USER_AGENT
from crawler.fetcher.base import BaseFetcher
from crawler.fetcher.proxy import ProxyManager
from crawler.storage.models import Article, CrawlSource


class WebFetcher(BaseFetcher):
    """抓取静态网页，返回原始 HTML 供 Parser 处理。"""

    def __init__(
        self,
        timeout: int = 30,
        max_retries: int = 3,
        user_agent: str = DEFAULT_USER_AGENT,
        request_delay: float = 2.0,
        proxy_manager: Optional[ProxyManager] = None,
    ):
        self.timeout = timeout
        self.max_retries = max_retries
        self.request_delay = request_delay
        self.proxy_manager = proxy_manager
        # 复用 Client 以获得连接池优势
        self._client = public_client(
            timeout=timeout,
            follow_redirects=True,
            headers={"User-Agent": user_agent},
        )
        self._proxy_client = None  # 按需创建

    def _get_client(self, proxy: Optional[str] = None) -> httpx.Client:
        """根据是否使用代理返回合适的 Client。"""
        if not proxy:
            return self._client
        # 需要代理时创建独立的 Client
        if self._proxy_client is None:
            self._proxy_client = public_client(
                timeout=self.timeout,
                follow_redirects=True,
                headers=self._client.headers,
                proxy=proxy,
            )
        else:
            # 代理变化时更新（极简处理：大多数场景代理池用同一个入口）
            pass
        return self._proxy_client

    def fetch(self, source: CrawlSource) -> list[Article]:
        """抓取网页并返回 Article 列表（仅含原始内容，需要 Parser 进一步处理）。"""
        html = self._fetch_url(source.url)

        return [
            Article(
                source=source.name,
                url=source.url,
                title="",  # Parser 会提取
                content_text="",  # Parser 会提取
                content_html=html,
                category=source.category,
            )
        ]

    def _fetch_url(self, url: str) -> str:
        """执行 HTTP GET 请求并返回响应文本（指数退避重试 + 代理轮换）。"""
        last_exc = None
        proxy = self.proxy_manager.get_proxy() if self.proxy_manager else None

        for attempt in range(self.max_retries):
            # 请求间隔，降低被反爬概率
            if attempt > 0 or self.request_delay > 0:
                time.sleep(self.request_delay)
            try:
                client = self._get_client(proxy)
                resp = safe_get(client, url)
                resp.raise_for_status()
                if proxy:
                    self.proxy_manager.report_success(proxy)
                return resp.text
            except httpx.HTTPStatusError as e:
                if proxy:
                    self.proxy_manager.report_failure(proxy)
                    # 换一个代理重试
                    proxy = self.proxy_manager.get_proxy()
                # 429 / 5xx 才重试，4xx 直接抛
                if e.response.status_code < 500 and e.response.status_code != 429:
                    raise
                last_exc = e
            except Exception as e:
                if proxy:
                    self.proxy_manager.report_failure(proxy)
                    proxy = self.proxy_manager.get_proxy()
                last_exc = e

            if attempt < self.max_retries - 1:
                time.sleep(2**attempt)  # 指数退避: 1s, 2s, 4s

        raise RuntimeError(f"抓取失败 ({self.max_retries} 次重试后): {last_exc}")

    def close(self):
        """释放 HTTP 客户端连接池。"""
        self._client.close()
        if self._proxy_client:
            self._proxy_client.close()
