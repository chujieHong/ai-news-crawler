"""钉钉机器人通知器。"""

import hashlib
import hmac
import json
import logging
import time
import base64
from typing import Optional

import httpx

from crawler.notifier.base import BaseNotifier
from crawler.notifier.digest_format import group_emoji, is_summary_useful
from crawler.storage.models import Article, Digest

logger = logging.getLogger(__name__)


class DingTalkNotifier(BaseNotifier):
    """钉钉群机器人通知器（支持加签模式）。"""

    def __init__(self, webhook_url: str, secret: str = ""):
        self.webhook_url = webhook_url
        self.secret = secret

    def send_article(self, article: Article) -> bool:
        content = self._format_article(article)
        return self._send_markdown(content)

    def send_digest(self, digest: Digest) -> bool:
        content = self._format_digest(digest)
        return self._send_markdown(content)

    def _format_article(self, article: Article) -> str:
        score = f" [{article.relevance_score:.1f}]" if article.relevance_score else ""
        summary = f"\n{article.summary[:200]}" if article.summary else ""
        return (
            f"# {article.title}{score}\n"
            f"> 来源：{article.source}\n"
            f"{summary}\n"
            f"---\n"
            f"[查看原文]({article.url})"
        )

    def _format_digest(self, digest: Digest) -> str:
        # 优先渲染分组速览，无分组回退旧的全量列表
        if getattr(digest, "sections", None):
            lines = [f"# {digest.title}"]
            if digest.summary:
                lines.append(f"> {digest.summary}")
            lines.append("---")
            total = 0
            for s in digest.sections:
                if not s.articles:
                    continue
                lines.append(f"### {group_emoji(s.title)} {s.title}（{len(s.articles)}篇）")
                for i, a in enumerate(s.articles, 1):
                    score = f" [{a.relevance_score:.2f}]" if a.relevance_score else ""
                    lines.append(f"{i}. [{a.title}]({a.url}){score}")
                    if is_summary_useful(a.summary):
                        lines.append(f"> {a.summary[:60]}")
                    total += 1
            lines.append("---")
            lines.append(f"— 共 {total} 篇 —")
            return "\n".join(lines)

        lines = [f"# {digest.title}"]
        if digest.summary:
            lines.append(f"> {digest.summary}")
        lines.append("---")
        for a in digest.articles[:10]:
            lines.append(f"- [{a.title}]({a.url})")
        if len(digest.articles) > 10:
            lines.append(f"\n...及其他 {len(digest.articles) - 10} 篇")
        return "\n".join(lines)

    def _get_signed_url(self) -> str:
        if not self.secret:
            return self.webhook_url
        timestamp = str(int(time.time() * 1000))
        sign_string = f"{timestamp}\n{self.secret}"
        signature = base64.b64encode(
            hmac.new(self.secret.encode(), sign_string.encode(), hashlib.sha256).digest()
        ).decode()
        return f"{self.webhook_url}&timestamp={timestamp}&sign={signature}"

    def _send_markdown(self, content: str) -> bool:
        try:
            payload = {
                "msgtype": "markdown",
                "markdown": {"title": "AI 资讯", "text": content},
            }
            with httpx.Client(timeout=15) as client:
                resp = client.post(self._get_signed_url(), json=payload)
                resp.raise_for_status()
                result = resp.json()
                if result.get("errcode") != 0:
                    logger.warning(f"钉钉发送异常: {result}")
                    return False
                return True
        except Exception as e:
            logger.error("钉钉发送失败")
            logger.debug(f"钉钉发送失败详情: {e}")
            return False
