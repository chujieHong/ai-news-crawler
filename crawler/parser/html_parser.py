"""HTML 解析器 — 使用 BeautifulSoup 根据 CSS 选择器提取内容。"""

from bs4 import BeautifulSoup

from crawler.parser.base import BaseParser
from crawler.storage.models import Article


class HtmlParser(BaseParser):
    """使用 CSS 选择器从 HTML 中提取指定区域的内容。"""

    def __init__(self, selectors: dict | None = None):
        self.selectors = selectors or {}

    def parse(self, raw_html: str, source_url: str) -> Article:
        soup = BeautifulSoup(raw_html, "lxml")

        title = self._extract_text(soup, self.selectors.get("title", "title"))
        content_text = self._extract_by_selectors(soup)

        return Article(
            url=source_url,
            title=title,
            content_text=content_text,
            content_html=raw_html,
        )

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
