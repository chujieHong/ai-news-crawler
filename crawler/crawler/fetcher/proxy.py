"""IP 代理池管理器 — 自动轮换、失败黑名单、健康检查。

用法:
    proxy_mgr = ProxyManager.from_config(config)
    proxy = proxy_mgr.get_proxy()       # "http://user:pass@1.2.3.4:8080" or None
    # ... 发起请求 ...
    proxy_mgr.report_success(proxy)
    proxy_mgr.report_failure(proxy)     # 自动加入黑名单，60秒后重试
"""

import os
import random
import time
import logging
from typing import Optional

import httpx

logger = logging.getLogger(__name__)


class ProxyManager:
    """IP 代理池，支持自动轮换和失败隔离。

    策略:
    - 轮询调度（Round-robin），跳过黑名单中的代理
    - 失败代理加入黑名单 N 秒（指数退避）
    - 定期健康检查恢复可用代理
    """

    def __init__(
        self,
        proxies: Optional[list[str]] = None,
        test_url: str = "https://httpbin.org/ip",
        test_timeout: int = 5,
        blacklist_seconds: int = 60,
        max_retries_per_proxy: int = 3,
    ):
        """
        Args:
            proxies: 代理列表 ["http://ip:port", "socks5://ip:port", ...]
            test_url: 健康检查探测 URL
            test_timeout: 健康检查超时（秒）
            blacklist_seconds: 失败后黑名单基础时长（秒）
            max_retries_per_proxy: 单个代理失败多少次后永久标记
        """
        self._proxies = proxies or []
        self._test_url = test_url
        self._test_timeout = test_timeout
        self._blacklist_seconds = blacklist_seconds
        self._max_retries = max_retries_per_proxy

        # proxy → {"failures": int, "next_retry": float, "permanent": bool}
        self._blacklist: dict[str, dict] = {}
        self._index = 0

    @classmethod
    def from_config(cls, proxy_config: dict) -> "ProxyManager":
        """从配置字典创建。支持三种代理源：
        1. config.proxy.list: 静态代理列表
        2. 环境变量 PROXY_LIST: 逗号分隔的代理 URL
        3. config.proxy.url_template + config.proxy.fetch_url: 动态获取
        """
        proxy_list: list[str] = []

        # 来源1: 环境变量
        env_proxies = os.getenv("PROXY_LIST", "")
        if env_proxies:
            proxy_list.extend(p.strip() for p in env_proxies.split(",") if p.strip())

        # 来源2: 配置文件静态列表
        static_list = proxy_config.get("proxy_list", proxy_config.get("list", []))
        if isinstance(static_list, list):
            proxy_list.extend(p for p in static_list if p not in proxy_list)

        # 来源3: 动态抓取（代理 API 接口）
        fetch_url = proxy_config.get("fetch_url", "")
        if fetch_url:
            try:
                resp = httpx.get(fetch_url, timeout=10)
                data = resp.json()
                # 支持多种返回格式: ["http://...", ...] or {"proxies": [...]}
                if isinstance(data, list):
                    proxy_list.extend(p for p in data if p not in proxy_list)
                elif isinstance(data, dict):
                    for key in ("proxies", "data", "list"):
                        items = data.get(key, [])
                        if isinstance(items, list):
                            proxy_list.extend(p for p in items if p not in proxy_list)
                            break
            except Exception as e:
                logger.warning(f"动态代理获取失败: {e}")

        return cls(
            proxies=proxy_list,
            test_url=proxy_config.get("test_url", "https://httpbin.org/ip"),
            test_timeout=proxy_config.get("test_timeout", 5),
            blacklist_seconds=proxy_config.get("blacklist_seconds", 60),
            max_retries_per_proxy=proxy_config.get("max_retries", 3),
        )

    @property
    def available_count(self) -> int:
        """可用代理数量。"""
        now = time.time()
        return sum(
            1 for p in self._proxies
            if p not in self._blacklist
            or self._blacklist[p].get("next_retry", 0) <= now
        )

    @property
    def total_count(self) -> int:
        return len(self._proxies)

    def get_proxy(self) -> Optional[str]:
        """获取下一个可用代理。无可用代理时返回 None（走直连）。"""
        if not self._proxies:
            return None

        now = time.time()
        for _ in range(len(self._proxies)):
            self._index = (self._index + 1) % len(self._proxies)
            proxy = self._proxies[self._index]

            bl = self._blacklist.get(proxy)
            if bl:
                if bl.get("permanent"):
                    continue
                if bl.get("next_retry", 0) > now:
                    continue  # 还在黑名单期

            return proxy

        # 所有代理都不可用 → 清临时黑名单再试一次
        self._flush_temp_blacklist()
        return self._proxies[self._index % len(self._proxies)] if self._proxies else None

    def report_success(self, proxy: Optional[str]):
        """报告代理请求成功，重置其失败计数。"""
        if proxy and proxy in self._blacklist:
            del self._blacklist[proxy]

    def report_failure(self, proxy: Optional[str]):
        """报告代理请求失败，加入黑名单。"""
        if not proxy:
            return

        now = time.time()
        bl = self._blacklist.get(proxy)

        if bl:
            bl["failures"] += 1
            if bl["failures"] >= self._max_retries:
                bl["permanent"] = True
                logger.warning(f"代理 {proxy} 永久标记为不可用")
                return
        else:
            self._blacklist[proxy] = {"failures": 1, "next_retry": 0, "permanent": False}
            bl = self._blacklist[proxy]

        # 指数退避: 60s, 120s, 240s ...
        delay = self._blacklist_seconds * (2 ** (bl["failures"] - 1))
        bl["next_retry"] = now + delay
        logger.info(f"代理 {proxy} 失败 #{bl['failures']}，黑名单 {delay}s")

    def test_proxy(self, proxy: str) -> bool:
        """健康检查：测试单个代理是否可用。"""
        try:
            resp = httpx.get(
                self._test_url,
                proxies={"all://": proxy},
                timeout=self._test_timeout,
            )
            return resp.is_success
        except Exception:
            return False

    def test_all(self):
        """批量健康检查，恢复可用代理。"""
        now = time.time()
        for proxy in self._proxies:
            bl = self._blacklist.get(proxy)
            if bl and bl.get("next_retry", 0) > now:
                continue  # 还没到重试时间
            if self.test_proxy(proxy):
                self.report_success(proxy)
                logger.info(f"代理 {proxy} 健康检查通过，已恢复")

    def _flush_temp_blacklist(self):
        """清空所有临时黑名单。"""
        now = time.time()
        self._blacklist = {
            k: v for k, v in self._blacklist.items()
            if v.get("permanent")
        }
