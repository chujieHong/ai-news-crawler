"""HTML 解析器 — 使用 BeautifulSoup 根据 CSS 选择器提取内容。

支持两种模式：
1. 单页模式 — parse() 提取单篇文章（博客正文等）
2. 列表模式 — parse_list() 从列表页提取多篇文章（搜索结果/论文列表等）
"""

from urllib.parse import urljoin, urlparse, urlencode, parse_qs

from bs4 import BeautifulSoup

from crawler.parser.base import BaseParser
from crawler.storage.models import Article


class HtmlParser(BaseParser):
    """使用 CSS 选择器从 HTML 中提取指定区域的内容。

    支持 selectors 字典:
        title, content, article, author, date
    """

    def __init__(self, selectors: dict | None = None):
        self.selectors = selectors or {}

    def parse(self, raw_html: str, source_url: str) -> Article:
        """解析单个页面的内容（博客正文等）。"""
        soup = BeautifulSoup(raw_html, "lxml")

        title = self._extract_text(soup, self.selectors.get("title", "title"))
        content_text = self._extract_by_selectors(soup)
        author = self._extract_meta(soup, self.selectors.get("author", ""))
        date_str = self._extract_meta(soup, self.selectors.get("date", ""))

        return Article(
            source="",  # pipeline 会填充 source.name
            url=source_url,
            title=title,
            author=author or None,
            content_text=content_text,
            content_html=raw_html,
        )

    def parse_list(self, raw_html: str, source_url: str) -> list[Article]:
        """从列表页提取多篇文章（搜索结果/论文列表/视频列表等）。

        使用 selectors 中的 article 选择器定位每个条目容器，
        然后在容器范围内按 title/content 选择器提取字段。

        如果未指定 article 选择器，退化为单篇解析。
        """
        soup = BeautifulSoup(raw_html, "lxml")
        article_sel = self.selectors.get("article", "")

        if not article_sel:
            # 无 article 选择器 → 退化为单篇
            return [self.parse(raw_html, source_url)]

        containers = soup.select(article_sel)
        if not containers:
            # 选择器不匹配 → 退化为单篇
            return [self.parse(raw_html, source_url)]

        articles = []
        for container in containers:
            article = self._parse_container(container, source_url)
            if article:
                articles.append(article)

        return articles

    def _parse_container(self, container, source_url: str) -> Article | None:
        """从单个容器元素中提取一篇文章。"""
        title_sel = self.selectors.get("title", "title")
        title = self._extract_text_in_container(container, title_sel)
        if not title:
            return None

        # 提取链接
        url = self._extract_link_in_container(container, title_sel, source_url)
        if not url or not self._filter_url(url):
            return None

        # 提取内容
        content_sel = self.selectors.get("content", "")
        content_text = ""
        if content_sel:
            content_text = self._extract_text_in_container(container, content_sel)

        # 提取作者
        author = None
        author_sel = self.selectors.get("author", "")
        if author_sel:
            author = self._extract_text_in_container(container, author_sel)

        return Article(
            source="",  # pipeline 会填充
            url=url,
            title=title.strip(),
            author=author or None,
            content_text=content_text,
            content_html=str(container),
        )

    @staticmethod
    def _extract_text_in_container(container, selector: str) -> str:
        """在指定容器内通过 CSS 选择器提取文本。"""
        if not selector:
            return ""
        # 支持多个备选选择器，逗号分隔
        for sel in [s.strip() for s in selector.split(",") if s.strip()]:
            elem = container.select_one(sel)
            if elem:
                text = elem.get_text(strip=True)
                if text:
                    return text
        return ""

    @staticmethod
    def _extract_link_in_container(container, title_selector: str, base_url: str) -> str:
        """在容器内提取文章链接。

        优先级：
        1. 标题选择器对应的 <a> 标签
        2. 容器内第一个 <a> 标签（href 含路径特征）
        3. 容器内符合特定规则的链接
        """
        # 从标题元素或其父链找链接
        for sel in [s.strip() for s in title_selector.split(",") if s.strip()]:
            elem = container.select_one(sel)
            if elem:
                # 如果标题元素本身是 a 标签
                if elem.name == "a" and elem.get("href"):
                    href = elem["href"]
                    return _normalize_url(href, base_url)
                # 在标题元素内部找 a 标签
                a = elem.select_one("a")
                if a and a.get("href"):
                    href = a["href"]
                    return _normalize_url(href, base_url)
                # 在标题元素的父链找 a 标签
                parent = elem.parent
                while parent and parent != container:
                    if parent.name == "a" and parent.get("href"):
                        href = parent["href"]
                        return _normalize_url(href, base_url)
                    parent = parent.parent

        # 回退：找容器内第一个有意义的链接
        all_links = container.select("a[href]")
        for a in all_links:
            href = a.get("href", "")
            if not href:
                continue
            # 过滤掉明显的非文章链接
            if any(skip in href for skip in ["javascript:", "#", "mailto:"]):
                continue
            return _normalize_url(href, base_url)

        return ""

    def _filter_url(self, url: str) -> bool:
        """过滤掉非文章/非视频的链接（如直播间、广告、付费课程等）。"""
        skip_patterns = [
            "live.bilibili.com",
            "cm.bilibili.com",
            "/cheese/play",
            "/blackboard/",
            "javascript:",
        ]
        return not any(p in url for p in skip_patterns)

    def _extract_by_selectors(self, soup: BeautifulSoup) -> str:
        """按优先级依次尝试各选择器，返回第一个有结果的内容。"""
        # 尝试 content 选择器
        content_selector = self.selectors.get("content", "")
        if content_selector:
            text = self._extract_text(soup, content_selector)
            if text:
                return text

        # 尝试 article 选择器
        article_selector = self.selectors.get("article", "")
        if article_selector:
            text = self._extract_text(soup, article_selector)
            if text:
                return text

        # 兜底：取 body 全部文本
        body = soup.find("body")
        if body:
            return body.get_text(separator="\n", strip=True)

        return soup.get_text(separator="\n", strip=True)

    @staticmethod
    def _extract_text(soup: BeautifulSoup, selector: str) -> str:
        """通过 CSS 选择器提取文本。"""
        if not selector:
            return ""
        elements = soup.select(selector)
        if not elements:
            return ""
        return "\n".join(elem.get_text(strip=True) for elem in elements)

    @staticmethod
    def _extract_meta(soup: BeautifulSoup, selector: str) -> str:
        """提取元信息（author/date 等），支持 CSS 选择器或 meta 标签名。"""
        if not selector:
            return ""
        # 先尝试按 CSS 选择器
        elem = soup.select_one(selector)
        if elem:
            text = elem.get_text(strip=True)
            if text:
                return text
            # 也检查 datetime 属性（<time datetime="...">）
            dt = elem.get("datetime") or elem.get("content")
            if dt:
                return dt
        # 尝试 meta 标签
        meta = soup.find("meta", attrs={"name": selector})
        if meta:
            return meta.get("content", "")
        meta = soup.find("meta", attrs={"property": selector})
        if meta:
            return meta.get("content", "")
        return ""


# 已知追踪参数名（添加到此处即可过滤更多）
_TRACKING_PARAMS = {
    "spm", "from", "ref", "utm_source", "utm_medium", "utm_campaign",
    "utm_term", "utm_content", "fbclid", "gclid", "gclsrc", "dclid",
    "gbraid", "wbraid", "msclkid", "mc_cid", "mc_eid", "source",
    "gi", "trk", "sc_channel", "sc_campaign",
}


def _normalize_url(href: str, base_url: str) -> str:
    """规范化链接：处理相对路径、协议省略、移除非必须追踪参数。"""
    if not href:
        return ""
    # //www.example.com/path → https://www.example.com/path
    if href.startswith("//"):
        href = "https:" + href
    # /path → https://domain/path
    elif not href.startswith("http"):
        href = urljoin(base_url, href)

    # 移除常见的追踪参数
    try:
        parsed = urlparse(href)
        if parsed.query:
            params = parse_qs(parsed.query)
            cleaned = {k: v for k, v in params.items() if k not in _TRACKING_PARAMS}
            if cleaned:
                href = parsed._replace(query=urlencode(cleaned, doseq=True)).geturl()
            else:
                href = parsed._replace(query="").geturl()
    except Exception:
        pass  # URL 解析失败时返回原始链接

    return href
