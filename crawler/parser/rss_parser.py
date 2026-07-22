"""RSS 条目解析器 — 在 RssFetcher 预处理基础上做二次清洗。"""

from crawler.parser.base import BaseParser
from crawler.storage.models import Article


class RssParser(BaseParser):
    """对 RSS 已经提取的内容做进一步清洗。"""

    def parse(self, raw_content: str, source_url: str) -> Article:
        """RSS 内容通常是纯文本或简单 HTML，主要做文本清理。"""
        import re
        # 去除多余空白
        clean = re.sub(r"\s+", " ", raw_content).strip()
        # 截断过长内容
        if len(clean) > 10000:
            clean = clean[:10000]

        return Article(
            url=source_url,
            content_text=clean,
        )
