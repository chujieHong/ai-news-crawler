"""Parser 抽象基类 — 内容提取器的统一接口。"""

from abc import ABC, abstractmethod
from crawler.storage.models import Article


class BaseParser(ABC):
    """解析器基类，从原始 HTML/XML 中提取结构化的文章内容。"""

    @abstractmethod
    def parse(self, raw_content: str, source_url: str) -> Article:
        """将原始内容解析为 Article 对象。"""
        ...
