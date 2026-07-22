"""LLM 驱动的文章相关性评分。"""

import json
import logging
from typing import Optional

from crawler.llm.client import LLMClient
from crawler.llm.prompts import FILTER_PROMPT
from crawler.storage.models import Article

logger = logging.getLogger(__name__)


class LLMFilter:
    """使用 LLM 判断文章是否与用户兴趣相关。"""

    def __init__(self, interests: list[str], llm_client: Optional[LLMClient] = None,
                 threshold: float = 0.6):
        self.interests = interests
        self.llm = llm_client or LLMClient()
        self.threshold = threshold

    def score(self, article: Article) -> float:
        """对文章进行相关性评分，返回 0.0-1.0。"""
        if not self.llm.is_available():
            return 1.0  # 没有 LLM 时默认通过

        interests_text = "\n".join(f"- {t}" for t in self.interests)
        summary = (article.summary or article.content_text)[:800]

        prompt = FILTER_PROMPT.format(
            interests=interests_text,
            title=article.title,
            summary=summary,
        )

        try:
            text = self.llm.chat(
                messages=[
                    {"role": "system", "content": "你是一个 AI 资讯筛选助手。请严格按 JSON 格式返回。"},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=256,
                temperature=0.1,
                json_mode=True,
            )
            result = json.loads(text)
            score = float(result.get("score", 0))
            return max(0.0, min(1.0, score))

        except Exception as e:
            logger.warning(f"LLM 评分失败 (将默认通过): {e}")
            return 1.0

    def is_relevant(self, article: Article) -> bool:
        """判断文章是否相关（评分 >= 阈值）。"""
        score = self.score(article)
        article.relevance_score = score
        return score >= self.threshold
