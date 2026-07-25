"""企业微信 / Server酱 通知器。"""

import json
import logging
from typing import Optional

import httpx

from crawler.notifier.base import BaseNotifier
from crawler.storage.models import Article, Digest

logger = logging.getLogger(__name__)


class WeComNotifier(BaseNotifier):
    """企业微信群机器人通知器。"""

    def __init__(self, webhook_url: str):
        self.webhook_url = webhook_url

    def send_article(self, article: Article) -> bool:
        content = self._format_article(article)
        return self._send_markdown(content)

    def send_digest(self, digest: Digest) -> bool:
        content = self._format_digest(digest)
        return self._send_markdown(content)

    def _format_article(self, article: Article) -> str:
        summary = f"\n>{article.summary[:200]}" if article.summary else ""
        return (
            f"## {article.title}\n"
            f"> 来源：{article.source}\n"
            f"{summary}\n"
            f"> [查看原文]({article.url})"
        )

    def _format_digest(self, digest: Digest) -> str:
        lines = [f"## {digest.title}"]
        if digest.summary:
            lines.append(f"> {digest.summary}")
        for a in digest.articles[:10]:
            lines.append(f"- [{a.title}]({a.url})")
        if len(digest.articles) > 10:
            lines.append(f"\n...及其他 {len(digest.articles) - 10} 篇")
        return "\n".join(lines)

    def _send_markdown(self, content: str) -> bool:
        try:
            payload = {
                "msgtype": "markdown",
                "markdown": {"content": content},
            }
            with httpx.Client(timeout=15) as client:
                resp = client.post(self.webhook_url, json=payload)
                resp.raise_for_status()
                result = resp.json()
                if result.get("errcode") != 0:
                    logger.warning(f"企业微信发送异常: {result}")
                    return False
                return True
        except Exception as e:
            logger.error("企业微信发送失败")
            logger.debug(f"企业微信发送失败详情: {e}")
            return False


class ServerChanNotifier(BaseNotifier):
    """Server酱 (PushBear) 通知器。"""

    def __init__(self, send_key: str):
        self.api_url = f"https://sctapi.ftqq.com/{send_key}.send"

    def send_article(self, article: Article) -> bool:
        summary = article.summary or article.content_text[:200]
        return self._send(article.title, f"{summary}\n\n[原文]({article.url})")

    def send_digest(self, digest: Digest) -> bool:
        content = f"{digest.summary or ''}\n\n"
        for a in digest.articles[:10]:
            content += f"- [{a.title}]({a.url})\n"
        return self._send(digest.title or "日报", content)

    def _send(self, title: str, content: str) -> bool:
        try:
            with httpx.Client(timeout=15) as client:
                resp = client.post(self.api_url, data={"title": title, "desp": content})
                resp.raise_for_status()
                return True
        except Exception as e:
            logger.error("Server酱 发送失败")
            logger.debug(f"Server酱 发送失败详情: {e}")
            return False
