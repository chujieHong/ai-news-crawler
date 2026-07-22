"""
实时查询模块（通用搜索引擎模式）
你说查什么，直接去 Bing、知乎、B站、米游社搜，快速汇总
"""
from dataclasses import dataclass
from typing import List, Optional
import httpx
from bs4 import BeautifulSoup
from urllib.parse import urljoin, quote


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
    """搜索引擎配置"""
    name: str
    search_url_pattern: str  # 搜索URL，比如 "https://www.bing.com/search?q={query}"
    link_selector: str       # 找搜索结果链接的CSS选择器
    title_selector: str      # 找标题的CSS选择器


ENGINES = [
    SearchEngine(
        name="必应",
        search_url_pattern="https://www.bing.com/search?q={query}",
        link_selector="ol#b_results li.b_algo h2 a",
        title_selector="h2",
    ),
    SearchEngine(
        name="B站",
        search_url_pattern="https://search.bilibili.com/all?keyword={query}",
        link_selector=".video-list a.title",
        title_selector="a.title",
    ),
    SearchEngine(
        name="知乎",
        search_url_pattern="https://www.zhihu.com/search?q={query}&type=content",
        link_selector=".ContentItem-title a",
        title_selector=".ContentItem-title",
    ),
]


class RealtimeSearcher:
    """通用实时搜索器"""

    def __init__(self):
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        }

    def search(
        self,
        query: str,
        max_per_engine: int = 5
    ) -> List[SearchResult]:
        """
        去所有配置的搜索引擎搜索，返回聚合结果
        """
        all_results = []
        query_encoded = quote(query, safe="")

        for engine in ENGINES:
            try:
                results = self._search_one_engine(
                    engine,
                    query_encoded,
                    max_per_engine
                )
                all_results.extend(results)
            except Exception as e:
                print(f"  [{engine.name}] 查询失败: {e}")
                continue

        return all_results

    def _search_one_engine(
        self,
        engine: SearchEngine,
        query: str,
        max_items: int
    ) -> List[SearchResult]:
        """去单个搜索引擎搜索"""
        url = engine.search_url_pattern.format(query=query)
        results = []

        with httpx.Client(timeout=30, follow_redirects=True) as client:
            resp = client.get(url, headers=self.headers)
            resp.encoding = "utf-8"
            soup = BeautifulSoup(resp.text, "lxml")

        # 查找所有链接
        links = soup.select(engine.link_selector)
        for a_tag in links[:max_items]:
            href = a_tag.get("href", "")
            if not href:
                continue

            # 处理相对链接
            if not href.startswith("http"):
                href = urljoin(url, href)

            # 获取标题
            title = a_tag.get_text(strip=True) or "无标题"

            results.append(SearchResult(
                source=engine.name,
                title=title,
                url=href,
            ))

        return results
