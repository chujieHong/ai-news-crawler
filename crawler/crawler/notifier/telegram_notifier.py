"""Telegram Bot 通知器。"""

import logging
from typing import Optional

import httpx

from crawler.notifier.base import BaseNotifier
from crawler.notifier.digest_format import group_emoji, is_summary_useful
from crawler.storage.models import Article, Digest

logger = logging.getLogger(__name__)


class TelegramNotifier(BaseNotifier):
    """通过 Telegram Bot 发送通知。"""

    def __init__(self, bot_token: str, chat_id: str):
        self.api_url = f"https://api.telegram.org/bot{bot_token}"
        self.chat_id = chat_id

    def send_article(self, article: Article) -> bool:
        text = self._format_article(article)
        return self._send(text)

    def send_digest(self, digest: Digest) -> bool:
        text = self._format_digest(digest)
        return self._send(text)

    def _format_article(self, article: Article) -> str:
        score = f" [{article.relevance_score:.1f}]" if article.relevance_score else ""
        summary = f"\n\n{article.summary[:300]}" if article.summary else ""
        return (
            f"*{article.title}*{score}\n"
            f"_{article.source}_\n"
            f"{summary}\n\n"
            f"[查看原文]({article.url})"
        )

    def _format_digest(self, digest: Digest) -> str:
        # 优先渲染分组速览，无分组回退旧的全量列表
        if getattr(digest, "sections", None):
            lines = [f"*{digest.title}*"]
            if digest.summary:
                lines.append(f"\n{digest.summary}\n")
            total = 0
            for s in digest.sections:
                if not s.articles:
                    continue
                lines.append(f"*{group_emoji(s.title)} {s.title}*（{len(s.articles)}篇）")
                for i, a in enumerate(s.articles, 1):
                    score = f" [{a.relevance_score:.2f}]" if a.relevance_score else ""
                    lines.append(f"{i}. [{a.title}]({a.url}){score}")
                    if is_summary_useful(a.summary):
                        lines.append(f"   {a.summary[:60]}")
                    total += 1
                lines.append("")
            lines.append(f"— 共 {total} 篇 —")
            return "\n".join(lines)

        lines = [f"*{digest.title}*"]
        if digest.summary:
            lines.append(f"\n{digest.summary}\n")
        for i, a in enumerate(digest.articles[:10], 1):
            lines.append(f"{i}. [{a.title}]({a.url})")
        if len(digest.articles) > 10:
            lines.append(f"\n...及其他 {len(digest.articles) - 10} 篇")
        return "\n".join(lines)

    def _send(self, text: str) -> bool:
        try:
            with httpx.Client(timeout=15) as client:
                resp = client.post(
                    f"{self.api_url}/sendMessage",
                    json={
                        "chat_id": self.chat_id,
                        "text": text,
                        "parse_mode": "Markdown",
                        "disable_web_page_preview": True,
                    },
                )
                resp.raise_for_status()
                return True
        except Exception as e:
            logger.error("Telegram 发送失败")
            logger.debug(f"Telegram 发送失败详情: {e}")
            return False
