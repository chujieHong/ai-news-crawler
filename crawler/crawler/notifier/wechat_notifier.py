"""企业微信 / Server酱 通知器。"""

import json
import logging
from typing import Optional

import httpx

from crawler.notifier.base import BaseNotifier
from crawler.notifier.digest_format import render_digest_markdown
from crawler.storage.models import Article, Digest

logger = logging.getLogger(__name__)

# 企业微信 markdown 消息体硬限制 4096 字节，留安全余量
_WECOM_MARKDOWN_LIMIT = 3800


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
        """渲染日报：综述 + 按主题分组速览（每组带摘要 + 相关性评分）。

        企业微信 markdown 消息体硬限制 4096 字节，此处整体截断到 3800，
        截断顺序：先丢尾段组、再丢组内靠后的摘要行，保证不触发接口报错。
        """
        return render_digest_markdown(digest, _WECOM_MARKDOWN_LIMIT)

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
        # 标题单独作为消息标题传输，正文用分组速览（不含标题行，避免重复）
        content = render_digest_markdown(digest, limit=3800, with_header=False)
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
