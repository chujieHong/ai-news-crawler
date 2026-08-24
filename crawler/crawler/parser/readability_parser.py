"""可读性解析器 — 使用 trafilatura 提取正文（去广告、导航、侧栏）。"""

import trafilatura

from crawler.parser.base import BaseParser
from crawler.storage.models import Article


class ReadabilityParser(BaseParser):
    """使用 trafilatura 从 HTML 中提取正文内容。

    能有效去除导航栏、广告、评论区等噪音。
    """

    def parse(self, raw_html: str, source_url: str) -> Article:
        content_text = trafilatura.extract(
            raw_html,
            url=source_url,
            include_links=False,
            include_images=False,
            include_tables=True,
            output_format="txt",
            favor_precision=True,  # 宁缺毋滥
        ) or ""

        content_text = content_text.strip()

        return Article(
            source="",  # pipeline 会填充 source.name
            url=source_url,
            title="",   # 无元信息可提取，pipeline 后续可补
            content_text=content_text,
            content_html=raw_html,
        )
