"""实时查询快速测试"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from crawler.realtime.search import RealtimeSearcher
from rich.console import Console
from rich.table import Table

console = Console()


def test_query(query: str = "绝区零"):
    console.print(f"[bold]正在查询:[/] {query}\n")

    searcher = RealtimeSearcher()
    results = searcher.search(query, max_per_engine=5)

    if not results:
        console.print("[yellow]未找到结果[/]")
        return

    table = Table(title=f'实时查询结果: "{query}"')
    table.add_column("#", style="dim")
    table.add_column("来源", style="cyan")
    table.add_column("标题")
    table.add_column("链接", style="blue")

    for idx, r in enumerate(results, 1):
        # 截断长链接显示
        short_url = r.url[:50] + "..." if len(r.url) > 50 else r.url
        table.add_row(
            str(idx),
            r.source,
            r.title[:60],
            short_url
        )

    console.print(table)


if __name__ == "__main__":
    test_query("绝区零")
