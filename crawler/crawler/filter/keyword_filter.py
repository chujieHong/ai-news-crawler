"""关键词过滤器 — 快速预筛，不经过 LLM。"""

import re
from typing import Optional

from crawler.storage.models import Article


class KeywordFilter:
    """基于关键词白名单/黑名单的快速预筛。

    支持运行时更新模式：当用户通过 API 增删主题词时，include 模式
    会同时包含 config.yaml 的静态关键词和当前主题词派生的关键词，
    确保关键词预筛与 LLM 过滤器保持一致的方向。
    """

    def __init__(self, include_patterns: Optional[list[str]] = None,
                 exclude_patterns: Optional[list[str]] = None):
        """
        Args:
            include_patterns: 关键词白名单（正则），任一匹配则通过
            exclude_patterns: 关键词黑名单（正则），任一匹配则跳过
        """
        self._base_include = include_patterns or []   # config.yaml 的静态模式
        self._include = self._compile(include_patterns or [])
        self._exclude = self._compile(exclude_patterns or [])

    @staticmethod
    def _compile(patterns: list[str]) -> list[re.Pattern]:
        return [re.compile(p, re.IGNORECASE) for p in patterns if p]

    @staticmethod
    def _topics_to_pattern(topics: list[str]) -> str:
        """将主题词列表转为一条正则模式（精确匹配，忽略大小写）。

        Args:
            topics: 如 ["绝区零", "原神", "GPT-5"]

        Returns:
            正则字符串如 "绝区零|原神|GPT\\-5"
        """
        escaped = [re.escape(t) for t in topics if t.strip()]
        return "|".join(escaped)

    def update_patterns(self, include_patterns: Optional[list[str]] = None,
                        topics: Optional[list[str]] = None) -> None:
        """运行时更新关键词模式（同时更新静态模式和主题派生模式）。

        Args:
            include_patterns: 新的静态白名单模式（None 则不更新）
            topics: 当前主题词列表（None 则不更新），会被编译为额外白名单
        """
        if include_patterns is not None:
            self._base_include = include_patterns
        # 重建 _include：静态模式 + 从主题词派生的模式
        combined = list(self._base_include)
        if topics:
            topic_pattern = self._topics_to_pattern(topics)
            if topic_pattern:
                combined.append(topic_pattern)
        self._include = self._compile(combined)

    def _matches(self, text: str) -> bool:
        """单段文本的黑名单 + 白名单判定核心。

        黑名单优先（任一匹配则排除）；无白名单则默认通过；
        白名单任一匹配则通过。所有判断入口共用此方法，保证口径一致。
        """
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

    def is_relevant(self, article: Article) -> bool:
        """判断文章是否通过关键词预筛。

        匹配范围：标题 + 正文 + 关键词/标签。
        标签（如 B站视频的 tag 字段）可能包含主题词但不出现在标题中，
        纳入匹配范围可避免遗漏「标题不含主题词但标签命中」的内容。
        """
        text = f"{article.title} {article.content_text}"
        if article.keywords:
            text += " " + " ".join(article.keywords)
        return self._matches(text)

    def is_relevant_title(self, article: Article) -> bool:
        """仅按标题判断文章是否通过关键词预筛（相关推荐专用）。

        B站相关推荐接口返回的视频不含 tag 字段，无法做标签匹配，
        因此只对 title 做黑名单 + 白名单判断，避免遗漏或误拦。
        """
        return self._matches(article.title)

    def is_relevant_tags(self, tags: list[str]) -> bool:
        """仅按标签列表判断是否通过关键词预筛（B站标签兜底匹配）。

        将标签 join 成文本后用 _matches 判定，与标题判定共用同一套
        白名单/黑名单（含静态关键词 + 当前主题词派生模式），保证
        「标签含主题词 → 与标题含主题词同等通过」的口径一致。
        """
        text = ", ".join(t for t in tags if t)
        return self._matches(text)
