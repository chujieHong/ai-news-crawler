"""Digest 分组速览的共享格式化工具（emoji 映射、字节截断）。"""

from typing import Callable

# 主题词 → emoji 前缀映射，匹配不到兜底 📄
TOPIC_EMOJI: dict[str, str] = {
    # AI 资讯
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
    # 游戏主题
    "王者荣耀": "👑",
    "崩坏星穹铁道": "🚄",
    "星穹铁道": "🚄",
    "原神": "⚔️",
    "绝区零": "🎮",
    "杀戮尖塔": "🗼",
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


# LLM 空内容拒绝语常见片段，命中则视为无用摘要（子串匹配，覆盖多语序变体）
_SUMMARY_REFUSAL_MARKERS = (
    "抱歉", "无法提供", "内容为空", "请提供", "无法总结", "没有正文",
    "未包含正文", "未提供具体", "由于您未提供", "根据提供", "无法进行总结",
    "未给出", "并未给出", "并非科技新闻", "并非AI", "并非新闻", "并非关于",
    "并非科技", "没有具体正文", "仅包含标题", "仅提供标题", "无具体正文",
    "正文内容为空",
)


def is_summary_useful(summary: str) -> bool:
    """判断文章摘要是否值得在日报中展示（过滤空/拒绝语噪声）。"""
    if not summary:
        return False
    s = summary.strip()
    if len(s) < 10:
        return False
    return not any(m in s for m in _SUMMARY_REFUSAL_MARKERS)


def render_digest_markdown(digest, limit: int = 3800, with_header: bool = True) -> str:
    """渲染 Digest 为 markdown：综述 + 主题分组速览。

    有 sections 时渲染分组速览（每组带摘要 + 相关性评分）；无 sections 时
    回退扁平列表。limit 为 UTF-8 字节上限；with_header=False 时不含标题行
    （供 Server酱 等标题单独传输的渠道复用）。
    """
    head = [f"## 📰 {digest.title}"] if with_header else []
    if digest.summary:
        head.append(f"> {digest.summary}")

    if not digest.sections:
        body = [f"- [{a.title}]({a.url})" for a in digest.articles[:10]]
        if len(digest.articles) > 10:
            body.append(f"\n...及其他 {len(digest.articles) - 10} 篇")
        return truncate_bytes("\n\n".join(head + body), limit)

    body_lines = []
    total_shown = 0
    for s in digest.sections:
        if not s.articles:
            continue
        emoji = group_emoji(s.title)
        body_lines.append(f"### {emoji} {s.title}（{len(s.articles)}篇）")
        for i, a in enumerate(s.articles, 1):
            score = f" [{a.relevance_score:.2f}]" if a.relevance_score else ""
            body_lines.append(f"{i}. [{a.title}]({a.url}){score}")
            if is_summary_useful(a.summary):
                body_lines.append(f"> {a.summary[:60]}")
            total_shown += 1
        body_lines.append("")

    footer = f"--- {total_shown} 篇已收录 · {digest.period_end.astimezone().strftime('%m/%d %H:%M')} 自动推送"
    return truncate_bytes("\n".join(head + [""] + body_lines + [footer]), limit)