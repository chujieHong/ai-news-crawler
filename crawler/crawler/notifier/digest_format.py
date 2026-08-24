"""Digest 分组速览的共享格式化工具（emoji 映射、字节截断）。"""

from typing import Callable

# 主题词 → emoji 前缀映射，匹配不到兜底 📄
TOPIC_EMOJI: dict[str, str] = {
    "大模型": "🤖",
    "Agent": "🛠️",
    "AI Agent": "🛠️",
    "融资": "💰",
    "投融资": "💰",
    "芯片": "⚡",
    "算力": "⚡",
    "开源": "📦",
    "安全": "🛡️",
    "对齐": "🛡️",
    "中国": "🇨🇳",
}
DEFAULT_EMOJI = "📄"


def group_emoji(title: str) -> str:
    """根据组标题选择一个 emoji 前缀；匹配不到返回兜底 emoji。"""
    for kw, emoji in TOPIC_EMOJI.items():
        if kw in title:
            return emoji
    return DEFAULT_EMOJI


def truncate_bytes(text: str, limit: int, suffix: str = "") -> str:
    """按 UTF-8 字节数截断（企业微信按字节计数），保证编码后不超过 limit。"""
    if len(text.encode("utf-8")) <= limit:
        return text
    budget = limit - len(suffix.encode("utf-8"))
    out, size = "", 0
    for ch in text:
        b = len(ch.encode("utf-8"))
        if size + b > budget:
            break
        out += ch
        size += b
    return out + suffix