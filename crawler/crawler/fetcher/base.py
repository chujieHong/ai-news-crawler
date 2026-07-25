"""Fetcher 抽象基类 — 所有数据获取器的统一接口。"""

from abc import ABC, abstractmethod
from crawler.storage.models import Article, CrawlSource


class BaseFetcher(ABC):
    """数据获取器基类。

    每个子类实现一种来源类型的抓取逻辑。
    返回的 Article 对象至少包含: url, title, content_text。
    """

    @abstractmethod
    def fetch(self, source: CrawlSource) -> list[Article]:
        """从指定源抓取文章列表。"""
        ...

    def get_name(self) -> str:
        return self.__class__.__name__

    def close(self):
        """释放资源。子类如有 HTTP 连接池等资源应覆盖此方法。"""
        pass
