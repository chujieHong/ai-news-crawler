"""企业微信 / Server酱 通知器。"""

import json
import logging
from typing import Optional

import httpx

from crawler.notifier.base import BaseNotifier
from crawler.notifier.digest_format import group_emoji, truncate_bytes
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
        if not digest.sections:
            return self._format_digest_legacy(digest)

        # 1. 组装分组速览正文
        body_lines: list[str] = []
        total_shown = 0
        for s in digest.sections:
            if not s.articles:
                continue
            emoji = group_emoji(s.title)
            body_lines.append(f"### {emoji} {s.title}（{len(s.articles)}篇）")
            for i, a in enumerate(s.articles, 1):
                score = f" [{a.relevance_score:.2f}]" if a.relevance_score else ""
                body_lines.append(f"{i}. [{a.title}]({a.url}){score}")
                if a.summary:
                    body_lines.append(f"> {a.summary[:60]}")
                total_shown += 1
            body_lines.append("")

        # 2. 组装头部（标题 + 综述）与尾部计数
        head = [f"## 📰 {digest.title}"]
        if digest.summary:
            head.append(f"> {digest.summary}")
        footer_text = (
            f"--- {total_shown} 篇已收录 · {digest.period_end.strftime('%m/%d %H:%M')} 自动推送"
        )

        full = "\n".join(head + [""] + body_lines + [footer_text])
        return truncate_bytes(full, _WECOM_MARKDOWN_LIMIT)

    def _format_digest_legacy(self, digest: Digest) -> str:
        """旧版渲染（无 sections 时兜底）：综述 + 前 10 条链接。"""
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
