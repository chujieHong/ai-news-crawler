"""Shared quality rules: a description is not a video transcript."""

import re


def meaningful_text(text: str) -> str:
    lines = [
        line
        for line in (text or "").splitlines()
        if not re.match(r"^\s*(标签|tags?)\s*[:：]", line, re.I)
    ]
    return "\n".join(lines).strip()


def valid_summary(text: str) -> bool:
    text = (text or "").strip()
    if len(text) < 15:
        return False
    return not re.search(
        r"抱歉[，,]|请(?:您)?提供|无法(?:进行|为您|总结|生成|提炼|处理这个请求)|"
        r"未提供(?:具体|足够|正文|实质|文章)|没有(?:提供|实质性|具体正文)|"
        r"原文仅包含|根据您提供|由于您未提供",
        text,
    )


def summary_status(text: str, content: str) -> str:
    if text:
        return "ready" if valid_summary(text) else "invalid"
    return "insufficient" if len(meaningful_text(content)) < 80 else "unavailable"
