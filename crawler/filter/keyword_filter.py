"""关键词过滤器 — 快速预筛，不经过 LLM。"""

import re
from typing import Optional

from crawler.storage.models import Article


class KeywordFilter:
    """基于关键词白名单/黑名单的快速预筛。"""

    def __init__(self, include_patterns: Optional[list[str]] = None,
                 exclude_patterns: Optional[list[str]] = None):
        """
        Args:
            include_patterns: 关键词白名单（正则），任一匹配则通过
            exclude_patterns: 关键词黑名单（正则），任一匹配则跳过
        """
        self._include = self._compile(include_patterns or [])
        self._exclude = self._compile(exclude_patterns or [])

    @staticmethod
    def _compile(patterns: list[str]) -> list[re.Pattern]:
        return [re.compile(p, re.IGNORECASE) for p in patterns if p]

    def is_relevant(self, article: Article) -> bool:
        """判断文章是否通过关键词预筛。"""
        text = f"{article.title} {article.content_text}"

        # 黑名单优先：任一匹配则排除
        for pattern in self._exclude:
            if pattern.search(text):
                return False

        # 如果没有白名单，默认通过
        if not self._include:
            return True

        # 白名单：任一匹配则通过
        for pattern in self._include:
            if pattern.search(text):
                return True

        return False
