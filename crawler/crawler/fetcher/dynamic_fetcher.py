"""动态网页抓取器 — 使用 Playwright + 浏览器渲染 JS 后抓取。

支持：
- 代理穿透：BROWSER_PROXY 环境变量或 config.crawler.proxy.browser_proxy
- 浏览器指纹伪装：注入 stealth.js 绕过反爬检测
- 浏览器渠道配置：BROWSER_CHANNEL 环境变量（默认 msedge）
"""

import os
import logging
from typing import Optional

from playwright.sync_api import sync_playwright

from crawler.constants import DEFAULT_USER_AGENT
from crawler.fetcher.base import BaseFetcher
from crawler.fetcher.proxy import ProxyManager
from crawler.storage.models import Article, CrawlSource

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Stealth JS — 覆盖浏览器自动化检测指纹
# 来源: playwright-stealth 项目核心补丁
# ---------------------------------------------------------------------------
_STEALTH_JS = """
// 1. 覆盖 navigator.webdriver
Object.defineProperty(navigator, 'webdriver', { get: () => false });

// 2. 覆盖 chrome.runtime
window.chrome = { runtime: {} };

// 3. 覆盖 navigator.plugins 长度
Object.defineProperty(navigator, 'plugins', {
    get: () => [1, 2, 3, 4, 5],
});

// 4. 覆盖 navigator.languages
Object.defineProperty(navigator, 'languages', {
    get: () => ['zh-CN', 'zh'],
});

// 5. 覆盖 permissions
const originalQuery = window.navigator.permissions.query;
window.navigator.permissions.query = (params) => (
    params.name === 'notifications'
        ? Promise.resolve({ state: Notification.permission })
        : originalQuery(params)
);

// 6. 覆盖 WebGL 指纹
const getParameter = WebGLRenderingContext.prototype.getParameter;
WebGLRenderingContext.prototype.getParameter = function(p) {
    if (p === 37445) return 'Intel Inc.';
    if (p === 37446) return 'Intel Iris OpenGL Engine';
    return getParameter(p);
};

// 7. 覆盖屏幕尺寸（避免 headless 典型值）
Object.defineProperty(screen, 'width', { get: () => 1920 });
Object.defineProperty(screen, 'height', { get: () => 1080 });
"""


# ---------------------------------------------------------------------------
# Stealth 补丁工具函数
# ---------------------------------------------------------------------------
def _apply_stealth(page):
    """在页面上执行 stealth.js 补丁。"""
    try:
        page.add_init_script(_STEALTH_JS)
    except Exception as e:
        logger.warning(f"Stealth 注入失败: {e}")


class DynamicFetcher(BaseFetcher):
    """使用 Playwright 驱动浏览器抓取需要 JS 渲染的页面。

    浏览器渠道通过 BROWSER_CHANNEL 环境变量配置（默认 msedge），
    设置为空字符串则使用 Playwright 内置 Chromium。

    代理通过以下方式（优先级从高到低）：
    1. proxy_manager 参数
    2. config.crawler.proxy.browser_proxy 配置
    3. BROWSER_PROXY 环境变量
    """

    def __init__(
        self,
        timeout: int = 30000,
        proxy_manager: Optional[ProxyManager] = None,
        browser_proxy: str = "",
        stealth: bool = True,
    ):
        """
        Args:
            timeout: 页面加载超时（毫秒）
            proxy_manager: 代理池管理器（用于 HTTP 请求）
            browser_proxy: 浏览器代理地址，如 "http://127.0.0.1:8080"
            stealth: 是否注入浏览器指纹伪装
        """
        self.timeout = timeout
        self.proxy_manager = proxy_manager
        self.stealth = stealth
        self.browser_channel = os.getenv("BROWSER_CHANNEL", "msedge") or None

        # 浏览器代理优先级: 参数 > config > 环境变量
        self.browser_proxy = browser_proxy or os.getenv("BROWSER_PROXY", "")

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
        if os.getenv("APP_ENV") == "production":
            raise ValueError("生产动态抓取需要独立网络隔离，当前已禁用")
        from crawler.fetcher.network_policy import validate_url

        validate_url(url, resolve=True)
        launch_kwargs = {"headless": True}
        if self.browser_channel:
            launch_kwargs["channel"] = self.browser_channel

        # Playwright 代理配置（浏览器级别）
        if self.browser_proxy:
            launch_kwargs["proxy"] = {"server": self.browser_proxy}

        with sync_playwright() as p:
            browser = p.chromium.launch(**launch_kwargs)
            context = browser.new_context(
                user_agent=DEFAULT_USER_AGENT,
                viewport={"width": 1920, "height": 1080},
                locale="zh-CN",
                timezone_id="Asia/Shanghai",
            )

            def guard(route):
                try:
                    if route.request.url.startswith(("http://", "https://")):
                        validate_url(route.request.url, resolve=True)
                    elif not route.request.url.startswith(("data:", "blob:", "about:")):
                        raise ValueError("不支持的网络协议")
                    route.continue_()
                except Exception:
                    route.abort()

            context.route("**/*", guard)
            page = context.new_page()

            try:
                # 注入 stealth 补丁
                if self.stealth:
                    _apply_stealth(page)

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
