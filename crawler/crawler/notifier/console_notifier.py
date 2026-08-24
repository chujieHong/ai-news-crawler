"""终端输出通知器 — 用于测试和调试。

Windows 终端常见 GBK 编码，emoji(如 📋) 直接写会抛 UnicodeEncodeError。
这里给 rich console 一个 errors="replace" 的包装 file：emoji 降级为 '?'，
中文等 GBK 可编码字符完整保留，任何终端都能正常预览。
"""

import io
import sys

from rich.console import Console
from rich.table import Table

from crawler.notifier.base import BaseNotifier
from crawler.notifier.digest_format import group_emoji, is_summary_useful
from crawler.storage.models import Article, Digest


def _make_console() -> Console:
    """构建编码安全的 rich console（emoji 不可编码时降级为 '?'）。"""
    try:
        enc = sys.stdout.encoding or "utf-8"
        wrapped = io.TextIOWrapper(
            sys.stdout.buffer, encoding=enc, errors="replace", line_buffering=True
        )
        return Console(file=wrapped, legacy_windows=False, force_terminal=False)
    except Exception:
        return Console(legacy_windows=False, force_terminal=False)


console = _make_console()


class ConsoleNotifier(BaseNotifier):
    """在终端中以富文本形式输出抓取结果。"""

    def send_article(self, article: Article) -> bool:
        table = Table(show_header=False, box=None)
        table.add_column("Key", style="bold cyan", no_wrap=True)
        table.add_column("Value")

        table.add_row("来源", article.source)
        table.add_row("标题", article.title)
        if article.summary:
            table.add_row("摘要", article.summary[:200])
        if article.relevance_score is not None:
            bar = "█" * int(article.relevance_score * 10) + "░" * (10 - int(article.relevance_score * 10))
            table.add_row("相关度", f"{bar} {article.relevance_score:.1f}")
        table.add_row("链接", article.url)

        console.print(table)
        console.print()
        return True

    def send_digest(self, digest: Digest) -> bool:
        console.print(f"\n[bold yellow]📋 {digest.title}[/bold yellow]")
        console.print(f"  时段: {digest.period_start} ~ {digest.period_end}")
        if digest.summary:
            console.print(f"\n[italic]{digest.summary}[/italic]\n")

        # 优先渲染分组速览，无分组回退旧的全量列表
        if getattr(digest, "sections", None):
            for s in digest.sections:
                if not s.articles:
                    continue
                console.print(f"\n[bold]{group_emoji(s.title)} {s.title}[/bold]（{len(s.articles)}篇）")
                for i, article in enumerate(s.articles, 1):
                    score = f" [{article.relevance_score:.2f}]" if article.relevance_score is not None else ""
                    console.print(f"  {i}. [link={article.url}]{article.title}[/link]{score}")
                    if is_summary_useful(article.summary):
                        console.print(f"     {article.summary[:60]}...")
            return True

        for i, article in enumerate(digest.articles, 1):
            score = f" [{article.relevance_score:.1f}]" if article.relevance_score is not None else ""
            console.print(f"  {i}. [link={article.url}]{article.title}[/link]{score}")

            if article.summary:
                console.print(f"     {article.summary[:100]}...")
            console.print()

        return True
