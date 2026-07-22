"""终端输出通知器 — 用于测试和调试。"""

from datetime import datetime

from rich.console import Console
from rich.markdown import Markdown
from rich.table import Table

from crawler.notifier.base import BaseNotifier
from crawler.storage.models import Article, Digest

console = Console()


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

        for i, article in enumerate(digest.articles, 1):
            score = f" [{article.relevance_score:.1f}]" if article.relevance_score is not None else ""
            console.print(f"  {i}. [link={article.url}]{article.title}[/link]{score}")

            if article.summary:
                console.print(f"     {article.summary[:100]}...")
            console.print()

        return True
