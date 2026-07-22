"""资讯日报构建器 — 将文章分组汇总为 Digest。"""

from datetime import datetime, timedelta, timezone
from typing import Optional

from crawler.llm.client import LLMClient
from crawler.llm.prompts import DIGEST_PROMPT
from crawler.storage.models import Article, Digest
from crawler.storage.repository import ArticleRepository


class DigestBuilder:
    """构建日报/汇总对象。"""

    def __init__(self, llm_client: Optional[LLMClient] = None):
        self.llm = llm_client or LLMClient()

    def build(self, articles: list[Article], period_hours: int = 24,
              title: str = "") -> Digest:
        """从文章列表构建 Digest。"""
        now = datetime.now(timezone.utc)
        period_start = now - timedelta(hours=period_hours)
        period_end = now

        title = title or f"AI 资讯日报 ({now.strftime('%m-%d')})"

        digest = Digest(
            title=title,
            period_start=period_start,
            period_end=period_end,
            articles=articles,
        )

        # 如果有 LLM，生成综述
        if self.llm.is_available() and articles:
            try:
                articles_text = "\n\n".join(
                    f"- [{a.title}]({a.url})\n  {a.summary or a.content_text[:100]}"
                    for a in articles[:10]
                )
                prompt = DIGEST_PROMPT.format(articles=articles_text)
                digest.summary = self.llm.chat(
                    messages=[
                        {"role": "system", "content": "你是 AI 资讯日报编辑。"},
                        {"role": "user", "content": prompt},
                    ],
                    max_tokens=256,
                    temperature=0.3,
                )
            except Exception:
                pass

        return digest
