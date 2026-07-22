"""通知器抽象基类。"""

from abc import ABC, abstractmethod
from crawler.storage.models import Article, Digest


class BaseNotifier(ABC):
    """通知器基类，所有通知渠道统一继承此接口。"""

    @abstractmethod
    def send_article(self, article: Article) -> bool:
        """发送单条文章通知。"""

    @abstractmethod
    def send_digest(self, digest: Digest) -> bool:
        """发送日报汇总。"""

    def get_name(self) -> str:
        return self.__class__.__name__
