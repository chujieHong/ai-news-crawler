"""JSON API 接口抓取器 — 轮询 RESTful API 获取数据。

支持标准 RESTful API（HackerNews 等）以及嵌套数据结构的 API（如 B站）：
- 通过 api_params.data_path 指定嵌套路径（如 "data.result"）
- 通过 api_params.item_fields 映射自定义字段名
- 通过 api_params.warmup_url 在请求前预热（获取 Cookie / 反爬 token）
- 通过 api_params.related_api 支持"相关推荐"扩展抓取（B站 archive/related 接口）
- 通过 api_params.tags_api 支持获取视频完整标签（B站 tag/archive/tags 接口）
"""

import logging
import re
import httpx
from crawler.fetcher.network_policy import public_client, safe_get
from datetime import datetime
from typing import Optional

from crawler.constants import DEFAULT_USER_AGENT
from crawler.fetcher.base import BaseFetcher
from crawler.fetcher.proxy import ProxyManager
from crawler.storage.models import Article, CrawlSource

logger = logging.getLogger(__name__)

# 匹配 HTML 标签（如 B站搜索结果的 <em class="keyword">）
_HTML_TAG_RE = re.compile(r"<[^>]+>")

# B站 canonical 主链 URL 模板。
# 统一使用 av 格式（与搜索 API 的 arcurl 字段完全一致），
# 保证列表页与相关推荐中同一视频的 URL 相同，URL 精确去重才有效。
_AVID_URL_TEMPLATE = "http://www.bilibili.com/video/av{aid}"
_BVID_URL_TEMPLATE = "https://www.bilibili.com/video/{bvid}"


class ApiFetcher(BaseFetcher):
    """通用 JSON API 轮询器，适用于 HackerNews、B站、Dev.to 等 API。"""

    def __init__(
        self,
        timeout: int = 30,
        proxy_manager: Optional[ProxyManager] = None,
        user_agent: str = DEFAULT_USER_AGENT,
    ):
        self.timeout = timeout
        self.proxy_manager = proxy_manager
        self.user_agent = user_agent
        self._shared_client: Optional[httpx.Client] = None

    def _get_client(self) -> httpx.Client:
        """获取或创建共享的 httpx.Client（复用 Cookie 应对反爬）。"""
        if self._shared_client is None:
            self._shared_client = public_client(
                timeout=self.timeout,
                follow_redirects=True,
            )
        return self._shared_client

    def close(self):
        """释放共享 HTTP 客户端。"""
        if self._shared_client:
            self._shared_client.close()
            self._shared_client = None

    def fetch(self, source: CrawlSource) -> list[Article]:
        params = source.api_params or {}

        # 预热：先请求 warmup_url 获取 Cookie / 反爬 token（B站需要）
        warmup_url = params.get("warmup_url", "")
        if warmup_url:
            try:
                headers = {"User-Agent": self.user_agent}
                custom_headers = params.get("headers", {})
                if isinstance(custom_headers, dict):
                    headers.update(custom_headers)
                client = self._get_client()
                safe_get(client, warmup_url, headers=headers)
            except Exception:
                pass  # 预热失败不影响主请求

        data = self._call_api(source.url, params)
        if isinstance(data, dict) and data.get("code") not in (None, 0):
            raise RuntimeError(f"上游 API 业务错误 code={data['code']}")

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

    def fetch_related(self, source: CrawlSource, aid: str) -> list[Article]:
        """获取单个视频的"相关推荐"视频列表（B站 archive/related 接口）。

        由 pipeline 在对命中主题词的父视频扩展时调用，深度固定 1 层。

        Args:
            source: 数据源（提供 api_params 中的 related_api 模板和 headers）
            aid: 父视频的 AVID（从 av 链接提取，相关推荐接口支持 aid 参数）

        Returns:
            list[Article]：解析后的相关推荐视频；接口未配置/异常/空结果时返回 []
        """
        params = source.api_params or {}
        template = params.get("related_api", "")
        if not template or "{aid}" not in template:
            return []
        url = template.replace("{aid}", str(aid))

        # 关键：只透传 headers（Referer 等），不带 query_params/data_path，
        # 否则搜索源的 keyword/搜索类型会被拼到相关推荐 URL 上。
        call_params = {"headers": params.get("headers") or {}}
        try:
            resp = self._call_api(url, call_params)
        except Exception as e:
            logger.warning(f"相关推荐请求异常: aid={aid}: {e}")
            raise

        # B站业务错误走 HTTP 200 + code != 0（如 -412 风控），必须显式检查
        if not isinstance(resp, dict) or resp.get("code") != 0:
            code = resp.get("code") if isinstance(resp, dict) else resp
            raise RuntimeError(f"相关推荐接口 code={code}")

        data = resp.get("data")
        if not isinstance(data, list):
            # 空数组或结构异常 → 无相关推荐
            return []

        articles = []
        for item in data:
            article = self._parse_item(item, source, prefer_bvid=True)
            if article:
                articles.append(article)
        return articles

    def fetch_tags(self, source: CrawlSource, aid: str) -> list[str]:
        """获取单个视频的完整标签列表（B站 tag/archive/tags 接口）。

        由 pipeline 在对"标题未命中主题词"的视频做兜底判断时调用，
        判断标签中是否含主题词。相关推荐接口返回的视频不含 tag 字段，
        必须通过此接口获取。

        Args:
            source: 数据源（提供 api_params 中的 tags_api 模板和 headers）
            aid: 视频的 AVID

        Returns:
            list[str]：标签名列表；接口未配置/异常/空结果时返回 []
        """
        params = source.api_params or {}
        template = params.get("tags_api", "")
        if not template or "{aid}" not in template:
            return []
        url = template.replace("{aid}", str(aid))

        # 关键：只透传 headers（Referer 等），不带 query_params/data_path
        call_params = {"headers": params.get("headers") or {}}
        try:
            resp = self._call_api(url, call_params)
        except Exception as e:
            logger.warning(f"标签接口请求异常: aid={aid}: {e}")
            raise

        # B站业务错误走 HTTP 200 + code != 0（如 -412 风控），必须显式检查
        if not isinstance(resp, dict) or resp.get("code") != 0:
            code = resp.get("code") if isinstance(resp, dict) else resp
            raise RuntimeError(f"标签接口 code={code}")

        data = resp.get("data")
        if not isinstance(data, list):
            # 空数组或结构异常 → 无标签
            return []

        tags = []
        for item in data:
            name = item.get("tag_name") if isinstance(item, dict) else None
            if name and isinstance(name, str) and name.strip():
                tags.append(name.strip())
        return tags

    def _call_api(self, url: str, params: dict) -> dict | list:
        """调用 API 并解析 JSON 响应。"""
        headers = {
            "User-Agent": self.user_agent,
        }
        # 允许 api_params.headers 覆盖/追加自定义请求头（如 Referer）
        custom_headers = params.get("headers", {})
        if isinstance(custom_headers, dict):
            headers.update(custom_headers)

        proxy = self.proxy_manager.get_proxy() if self.proxy_manager else None
        client = self._get_client()
        if proxy:
            # 用了代理需要单独 client（httpx 不支持动态切换代理）
            with public_client(
                timeout=self.timeout,
                follow_redirects=True,
                proxy=proxy,
            ) as pc:
                resp = safe_get(
                    pc, url, headers=headers, params=params.get("query_params")
                )
                resp.raise_for_status()
                self.proxy_manager.report_success(proxy)
                return resp.json()

        resp = safe_get(client, url, headers=headers, params=params.get("query_params"))
        resp.raise_for_status()
        return resp.json()

    @staticmethod
    def _strip_html(text: str) -> str:
        """去除 HTML 标签（如 B站搜索结果的 <em> 高亮标记）。"""
        if not text:
            return text
        return _HTML_TAG_RE.sub("", text)

    @staticmethod
    def _extract_stats(item: dict) -> dict:
        """提取 B 站视频热度指标，兼容两种接口结构。

        - 搜索接口：扁平字段 play / like / favorites（无 coin）
        - 相关推荐：嵌套 stat 对象 view / like / coin / favorite
        返回仅含存在项的 {"play": int, "like": int, "coin": int, "favorite": int}。
        """
        stat = item.get("stat") or {}
        out = {}

        def pick(*keys):
            for k in keys:
                v = item.get(k)
                if v is None:
                    v = stat.get(k)
                if isinstance(v, (int, float)):
                    return int(v)
            return None

        play = pick("play", "view", "vv")
        if play is not None:
            out["play"] = play
        like = pick("like")
        if like is not None:
            out["like"] = like
        coin = pick("coin")
        if coin is not None:
            out["coin"] = coin
        favorite = pick("favorite", "favorites", "fav")
        if favorite is not None:
            out["favorite"] = favorite
        return out

    def _parse_item(
        self, item: dict, source: CrawlSource, prefer_bvid: bool = False
    ) -> Article | None:
        """将 API 返回的 JSON 对象转换为 Article。

        Args:
            item: API 返回的单个对象
            source: 数据源
            prefer_bvid: 为 True 时（相关推荐场景）优先构造 B站 canonical URL，
                保证与列表页 arcurl 格式一致（av 链接），URL 精确去重才有效。
                相关推荐对象没有 arcurl，若走默认链会选中 short_link_v2 短链，
                导致与库里主链 URL 无法去重。
                搜索源对象有 arcurl（优先级本就高于 short_link_v2），不受影响。
        """
        title = (
            item.get("title")
            or item.get("name")
            or item.get("question")
            or item.get("video_title")
            or ""
        )
        if not title:
            return None
        title = self._strip_html(title).strip()

        if prefer_bvid:
            # 相关推荐场景：优先用 aid 构造 av 链接（与 arcurl 完全一致），
            # 无 aid 时退回 bvid 构造 BV 链接。
            aid = item.get("aid")
            if aid:
                url = _AVID_URL_TEMPLATE.format(aid=aid)
            else:
                url = _BVID_URL_TEMPLATE.format(bvid=item.get("bvid", ""))
        else:
            url = (
                item.get("url")
                or item.get("link")
                or item.get("html_url")
                or item.get("arcurl")
                or item.get("short_link")
                or item.get("short_link_v2")
                or ""
            )
        # B站 bvid 构造完整链接
        if not url and item.get("bvid"):
            url = _BVID_URL_TEMPLATE.format(bvid=item["bvid"])
        # B站链接相对路径处理
        if url and not url.startswith("http"):
            if url.startswith("//"):
                url = "https:" + url
            elif url.startswith("/"):
                from urllib.parse import urlparse

                base = urlparse(source.url)
                url = f"{base.scheme}://{base.netloc}{url}"

        # 无 URL 的条目会共享空串 → 去重视为同一篇、save 的 ON CONFLICT(url)
        # 把新数据覆盖进同一行（静默丢数据）。无法去重就无法安全收录，直接跳过。
        if not url:
            logger.warning(f"{source.name}: API 条目缺少 URL，跳过: {title[:40]}")
            return None

        content = (
            item.get("text")
            or item.get("body")
            or item.get("description")
            or item.get("desc")
            or item.get("content")
            or ""
        )
        content = self._strip_html(str(content))

        # 提取标签（B站等平台返回的 tag 字段，逗号分隔）
        # 追加到 content_text 末尾，确保关键词过滤器能匹配到标签中的主题词
        tag_str = item.get("tag", "")
        if tag_str:
            tags = [t.strip() for t in tag_str.split(",") if t.strip()]
            if tags:
                content = f"{content}\n标签: {', '.join(tags)}"

        author = (
            item.get("by")
            or item.get("user")
            or item.get("author")
            or item.get("owner", {}).get("name")
            or None
        )

        published = None
        for key in (
            "time",
            "created_at",
            "created",
            "published_at",
            "date",
            "pubdate",
            "ctime",
            "uploadtime",
        ):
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
            title=title,
            author=author,
            published=published,
            content_text=content,
            category=source.category,
            stats=self._extract_stats(item) or None,
            content_kind="video" if "bilibili.com/video/" in url else "text",
            thumbnail=str(item.get("pic") or item.get("cover") or ""),
            duration=str(item.get("duration") or ""),
        )
