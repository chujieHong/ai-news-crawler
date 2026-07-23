"""文章优先级排序器。"""

import os
from datetime import datetime, timedelta, timezone

from crawler.storage.models import Article

# 无时区信息的默认时区偏移（小时），可通过环境变量覆盖
_DEFAULT_TZ_OFFSET_HOURS = int(os.getenv("DEFAULT_TZ_OFFSET_HOURS", "8"))


class Ranker:
    """综合新鲜度、源权重、LLM 评分对文章进行排序。"""

    def __init__(self, freshness_weight: float = 0.3,
                 source_weight: float = 0.2,
                 relevance_weight: float = 0.5):
        """
        Args:
            freshness_weight: 新鲜度权重
            source_weight: 来源权重
            relevance_weight: 相关性评分权重
        """
        self.freshness_weight = freshness_weight
        self.source_weight = source_weight
        self.relevance_weight = relevance_weight

    def rank(self, articles: list[Article], source_weights: dict[str, int] | None = None) -> list[Article]:
        """对文章列表进行综合排序，返回从高到低排列的列表。"""
        source_weights = source_weights or {}

        scored = []
        for article in articles:
            score = self._compute_score(article, source_weights)
            scored.append((score, article))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [a for _, a in scored]

    def _compute_score(self, article: Article, source_weights: dict[str, int]) -> float:
        """计算单个文章的综合得分。"""
        freshness = self._freshness_score(article)

        sw = source_weights.get(article.source, 1)
        source_score = min(sw / 5.0, 1.0)

        relevance = article.relevance_score or 0.5

        return (
            self.freshness_weight * freshness +
            self.source_weight * source_score +
            self.relevance_weight * relevance
        )

    @staticmethod
    def _freshness_score(article: Article) -> float:
        """计算新鲜度分数（最近 7 天为有效窗口）。"""
        now = datetime.now(timezone.utc)
        pub = article.published
        if not pub:
            return 0.3  # 无时间信息的默认值

        # 无时区 → 使用配置的默认偏移
        if pub.tzinfo is None:
            pub = pub.replace(tzinfo=timezone(timedelta(hours=_DEFAULT_TZ_OFFSET_HOURS)))

        hours_ago = (now - pub).total_seconds() / 3600
        if hours_ago < 1:
            return 1.0
        elif hours_ago < 24:
            return 0.9
        elif hours_ago < 72:
            return 0.7
        elif hours_ago < 168:  # 7 天
            return 0.4
        else:
            return 0.1
