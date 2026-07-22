"""LLM 驱动的文章摘要生成器。"""

import json
import logging
from typing import Optional

from crawler.llm.client import LLMClient
from crawler.llm.prompts import FILTER_PROMPT, KEYPOINTS_PROMPT, SUMMARY_PROMPT
from crawler.storage.models import Article

logger = logging.getLogger(__name__)


class Summarizer:
    """使用 LLM 生成文章摘要和关键点。"""

    def __init__(self, llm_client: Optional[LLMClient] = None):
        self.llm = llm_client or LLMClient()

    def summarize(self, article: Article, max_length: int = 200) -> str:
        """生成文章摘要。"""
        prompt = SUMMARY_PROMPT.format(
            title=article.title or "",
            content=article.content_text[:3000],
        )
        try:
            return self.llm.chat(
                messages=[
                    {"role": "system", "content": "你是一个专业的 AI 科技新闻分析师。"},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=512,
                temperature=0.3,
            )
        except Exception as e:
            logger.error(f"摘要生成失败: {e}")
            return ""

    def extract_keypoints(self, article: Article) -> list[str]:
        """提取关键要点。"""
        if not self.llm.is_available():
            return []

        prompt = KEYPOINTS_PROMPT.format(
            title=article.title or "",
            content=article.content_text[:3000],
        )
        try:
            text = self.llm.chat(
                messages=[
                    {"role": "system", "content": "你是一个专业的 AI 科技新闻分析师。"},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=512,
                temperature=0.3,
            )
            lines = [l.strip().lstrip("*-0123456789. ") for l in text.split("\n") if l.strip()]
            return [l for l in lines if len(l) > 5][:5]
        except Exception as e:
            logger.error(f"关键点提取失败: {e}")
            return []
