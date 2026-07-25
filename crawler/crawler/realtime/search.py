"""
实时查询模块（通用搜索引擎模式）
直接去 Bing、B站、知乎搜，快速汇总结果。

设计原则：
- 每个搜索引擎配置多个备选 CSS 选择器
- 所有选择器失效时启用启发式提取（找有文本的<a>链接）
- 选择器过期时仍能返回部分结果
"""
from dataclasses import dataclass, field
from typing import List, Optional
from urllib.parse import urljoin, urlparse, quote

import httpx
from bs4 import BeautifulSoup

from crawler.constants import DEFAULT_USER_AGENT


@dataclass
class SearchResult:
    """单条搜索结果"""
    source: str
    title: str
    url: str
    snippet: str = ""
    time_str: Optional[str] = None


@dataclass
class SearchEngine:
    """搜索引擎配置

    link_selectors: 按优先级排列的 CSS 选择器列表
    """
    name: str
    search_url_pattern: str
    link_selectors: List[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# 搜索引擎配置
# 每个引擎有多个备选选择器 + 通用启发式兜底
# ---------------------------------------------------------------------------
ENGINES = [
    SearchEngine(
        name="必应",
        search_url_pattern="https://www.bing.com/search?q={query}",
        link_selectors=[
            "ol#b_results li.b_algo h2 a",                # 旧版 Bing
            "#b_results .b_algo h2 a",                     # 新版 Bing
            "li.b_algo h2 a",                              # 再新一点的
        ],
    ),
    SearchEngine(
        name="B站",
        search_url_pattern="https://search.bilibili.com/all?keyword={query}",
        link_selectors=[
            ".video-list a.title",                         # 旧版
            "a[href*='/video/']",                          # 新版通用模式
            ".bili-video-card__info--tit",                 # 新版卡片
        ],
    ),
    SearchEngine(
        name="知乎",
        search_url_pattern="https://www.zhihu.com/search?q={query}&type=content",
        link_selectors=[
            ".ContentItem-title a",                        # 旧版
            'a[data-za-element-name="Title"]',             # 新版
        ],
    ),
]


class RealtimeSearcher:
    """通用实时搜索器，可自动降级提取。"""

    # 不提取的链接特征
    _SKIP_HREFS = {"javascript:", "mailto:", "tel:", "#", "void"}
    _SKIP_DOMAINS = {"www.bing.com", "bing.com"}

    def __init__(self):
        self.headers = {"User-Agent": DEFAULT_USER_AGENT}

    def search(self, query: str, max_per_engine: int = 5) -> List[SearchResult]:
        """去所有配置的搜索引擎搜索，返回聚合结果。"""
        all_results = []
        query_encoded = quote(query, safe="")

        for engine in ENGINES:
            try:
                results = self._search_one_engine(engine, query_encoded, max_per_engine)
                all_results.extend(results)
            except Exception as e:
                print(f"  [{engine.name}] 查询失败: {e}")
                continue

        return all_results

    def _search_one_engine(
        self, engine: SearchEngine, query: str, max_items: int
    ) -> List[SearchResult]:
        """单个搜索引擎搜索，多重策略降级。"""
        url = engine.search_url_pattern.format(query=query)
        results = []

        with httpx.Client(timeout=30, follow_redirects=True) as client:
            resp = client.get(url, headers=self.headers)
            resp.encoding = "utf-8"
            soup = BeautifulSoup(resp.text, "lxml")

        # 策略 1: 尝试所有配置的 CSS 选择器
        if engine.link_selectors:
            seen_urls = set()
            for selector in engine.link_selectors:
                links = soup.select(selector)
                for a_tag in links:
                    href = self._clean_href(a_tag.get("href", ""), url)
                    if not href or href in seen_urls:
                        continue
                    title = self._extract_title(a_tag, href)
                    if self._is_valid_result(title, href):
                        seen_urls.add(href)
                        results.append(SearchResult(
                            source=engine.name, title=title, url=href,
                        ))

        # 策略 2: 如果第一轮提取不到足够结果，用启发式兜底
        if len(results) < max_items:
            fallback = self._extract_fallback(soup, url, engine.name)
            existing_urls = {r.url for r in results}
            for r in fallback:
                if r.url not in existing_urls:
                    results.append(r)
                    existing_urls.add(r.url)

        return results[:max_items]

    def _extract_fallback(self, soup: BeautifulSoup, base_url: str,
                          source_name: str) -> List[SearchResult]:
        """启发式提取：不依赖特定选择器，找看起来像搜索结果的链接。

        规则:
        1. 找 <a> 标签，href 指向外部 URL
        2. 排除导航栏、页脚、菜单等（通过 <header>/<nav>/<footer> 排除）
        3. 优先取 <img alt="..."> 作为标题（B站等站点的标题在 img alt 中）
        4. 去重（同一 URL 取最佳标题）
        """
        seen = {}  # url -> SearchResult (保留最佳版本)
        content_keywords = ("search", "result", "card", "item", "list", "content")

        # 排除明显不是内容的区域
        for exclude_tag in ("nav", "header", "footer", "script", "style"):
            for tag in soup.find_all(exclude_tag):
                tag.decompose()

        for a_tag in soup.find_all("a", href=True):
            href = self._clean_href(a_tag["href"], base_url)
            if not href:
                continue

            # 取标题：优先用 <img alt>，其次用 <a> 文本，跳过纯数字/时长
            title = self._extract_title(a_tag, href)

            if not self._is_valid_result(title, href):
                continue

            # 同一 URL 保留最长标题（过滤掉"播放量+时长"之类的片段）
            existing = seen.get(href)
            if existing and len(title) < len(existing.title):
                continue

            seen[href] = SearchResult(
                source=source_name, title=title, url=href,
            )

        return list(seen.values())

    @staticmethod
    def _extract_title(a_tag, href: str) -> str:
        """从 <a> 标签中提取最佳标题。"""
        # 1. <img alt="..."> 优先（B站视频等）
        img = a_tag.find("img")
        if img and img.get("alt", "").strip():
            alt_text = img["alt"].strip()
            if len(alt_text) >= 4:
                return alt_text

        # 2. <a> 的直接文本内容
        text = a_tag.get_text(strip=True)
        if text and len(text) >= 4:
            return text

        # 3. title 属性
        title_attr = a_tag.get("title", "").strip()
        if title_attr:
            return title_attr

        return ""

    def _is_valid_result(self, title: str, href: str) -> bool:
        """判断是否是一个有效的搜索结果项。"""
        if not title or len(title) < 4:
            return False
        if not href:
            return False
        # 排除特定域名
        try:
            domain = urlparse(href).netloc
            if any(d in domain for d in self._SKIP_DOMAINS):
                return False
        except Exception:
            return False
        return True

    @staticmethod
    def _clean_href(href: str, base_url: str) -> str:
        """清理和规范化 href。"""
        if not href:
            return ""
        # 过滤明显非内容链接
        for skip in RealtimeSearcher._SKIP_HREFS:
            if href.startswith(skip):
                return ""
        # 协议相对路径
        if href.startswith("//"):
            href = "https:" + href
        # 相对路径
        elif not href.startswith("http"):
            href = urljoin(base_url, href)
        return href.split("#")[0]  # 去掉锚点
