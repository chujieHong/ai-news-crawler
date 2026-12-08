"""CLI 子命令实现。"""

import io
import logging
import sys

import click
from rich.console import Console
from rich.table import Table

from crawler.config import Config, load_sources
from crawler.scheduler.pipeline import CrawlPipeline
from crawler.storage.database import close_connection, get_connection
from crawler.storage.models import CrawlSource
from crawler.storage.repository import ArticleRepository
from crawler.realtime.search import RealtimeSearcher

logger = logging.getLogger(__name__)


def _make_console() -> Console:
    """构建编码安全的 rich console（GBK 终端下 emoji/• 降级为 '?'，避免崩溃）。"""
    try:
        enc = sys.stdout.encoding or "utf-8"
        wrapped = io.TextIOWrapper(
            sys.stdout.buffer, encoding=enc, errors="replace", line_buffering=True
        )
        return Console(file=wrapped, legacy_windows=False, force_terminal=False)
    except Exception:
        return Console(legacy_windows=False, force_terminal=False)


console = _make_console()


@click.command()
@click.option("--source", "-s", help="指定数据源名称，不指定则运行全部")
def crawl(source):
    """执行一次抓取"""

    if source:
        sources_data = load_sources()
        for s in sources_data:
            if s.get("name") == source:
                pipe = CrawlPipeline()
                src = CrawlSource(**s)
                count = pipe.run_source(src)
                console.print(f"[green]完成:[/] {source} - {count} 篇")
                return
        console.print(f"[red]未找到数据源:[/] {source}")
        return

    pipe = CrawlPipeline()
    total = pipe.run_all()
    console.print(f"[green]全部完成![/] 共抓取 {total} 篇文章")


@click.command()
@click.argument("query")
@click.option("--limit", "-l", default=10, help="返回数量")
def search(query, limit):
    """搜索已抓取的文章"""

    repo = ArticleRepository()
    results = repo.search(query, limit=limit)

    if not results:
        console.print("[yellow]未找到匹配文章[/]")
        return

    table = Table(title=f'搜索结果: "{query}"')
    table.add_column("#", style="dim")
    table.add_column("来源", style="cyan")
    table.add_column("标题")
    table.add_column("相关度")

    for i, a in enumerate(results, 1):
        score = f"{a.relevance_score:.1f}" if a.relevance_score else "-"
        table.add_row(str(i), a.source, a.title[:60], score)

    console.print(table)


@click.command(name="list")
@click.argument("target", type=click.Choice(["sources", "articles"]))
@click.option("--today", is_flag=True, help="仅显示今日文章")
@click.option("--limit", "-l", default=20)
def list_cmd(target, today, limit):
    """列出数据源或文章"""

    if target == "sources":
        sources = load_sources()
        table = Table(title="数据源列表")
        table.add_column("名称", style="cyan")
        table.add_column("类型")
        table.add_column("分类")
        table.add_column("状态")
        table.add_column("频率")

        for s in sources:
            status_str = "[green]启用[/]" if s.get("enabled") else "[dim]禁用[/]"
            table.add_row(s["name"], s["type"], s.get("category", "-"), status_str, s.get("schedule", "-"))

        console.print(table)

    elif target == "articles":
        repo = ArticleRepository()
        if today:
            articles = repo.get_recent(hours=24, limit=limit)
        else:
            articles = repo.get_recent(hours=168, limit=limit)

        table = Table(title=f"文章列表 ({len(articles)})")
        table.add_column("ID", style="dim")
        table.add_column("来源", style="cyan")
        table.add_column("标题")
        table.add_column("状态")

        for a in articles:
            table.add_row(str(a.id), a.source, a.title[:60], a.status.value)

        console.print(table)


@click.command()
def status():
    """查看系统状态"""

    conn = get_connection()
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) AS cnt FROM articles")
        total = cur.fetchone()["cnt"]
        cur.execute("SELECT COUNT(*) AS cnt FROM articles WHERE DATE(fetched_at) = CURDATE()")
        today = cur.fetchone()["cnt"]
        cur.execute("SELECT COUNT(*) AS cnt FROM articles WHERE status = 'new'")
        unprocessed = cur.fetchone()["cnt"]
        cur.execute("SELECT COUNT(DISTINCT source) AS cnt FROM articles")
        sources_count = cur.fetchone()["cnt"]
    close_connection()

    console.print("[bold]系统状态[/bold]\n")
    console.print(f"  总文章数:   {total}")
    console.print(f"  今日新增:   {today}")
    console.print(f"  待处理:     {unprocessed}")
    console.print(f"  数据源数:   {sources_count}")

    config = Config.load()
    providers = ", ".join(config.llm.provider_order) if config.llm.provider_order else "未配置"
    console.print(f"  LLM 提供商: {providers}")
    console.print(f"  通知模式:   {config.notifications.default_mode}")
    console.print(f"  数据目录:   {config.data_dir}")


@click.command()
@click.option("--send", is_flag=True, help="发送到通知渠道")
def digest(send):
    """构建并发送日报"""

    pipe = CrawlPipeline()
    if send:
        pipe.build_and_send_digest()
        console.print("[green]日报已生成并发送[/]")
    else:
        # 仅预览
        articles = pipe.article_repo.get_recent(hours=24)
        console.print(f"[bold]今日文章 ({len(articles)} 篇)[/bold]")
        for a in articles[:10]:
            score = f" [{a.relevance_score:.1f}]" if a.relevance_score else ""
            console.print(f"  • [link={a.url}]{a.title}[/link]{score}")


@click.command()
@click.argument("query")
@click.option("--max", "-m", default=5, help="每个网站最多返回几条")
def query(query, max):
    """
    实时查询（马上预设的几个网站搜，快速汇总结果）
    示例: python -m crawler query 绝区零
    """
    console.print(f"[bold]正在查询:[/] {query}")
    console.print()

    searcher = RealtimeSearcher()
    results = searcher.search(query, max_per_engine=max)

    if not results:
        console.print("[yellow]未找到结果[/]")
        return

    table = Table(title=f'实时查询结果: "{query}"')
    table.add_column("#", style="dim")
    table.add_column("来源", style="cyan")
    table.add_column("标题")
    table.add_column("摘要")

    for i, r in enumerate(results, 1):
        table.add_row(
            str(i),
            r.source,
            r.title[:50],
            r.snippet[:60]
        )

    console.print(table)
    console.print()


@click.command()
@click.option("--source", "-s", help="仅查看指定来源的指标")
@click.option("--reset", is_flag=True, help="重置所有指标")
def metrics(source, reset):
    """查看抓取监控指标"""

    from crawler.monitor.metrics import MetricsCollector
    from crawler.config import Config

    cfg = Config.load()
    mc = MetricsCollector(
        file_path=cfg.monitor.metrics_file,
        retention_hours=cfg.monitor.retention_hours,
    )

    if reset:
        mc.reset()
        console.print("[green]指标已重置[/]")
        return

    if source:
        stats = mc.get_source_stats(source)
        if not stats:
            console.print(f"[yellow]未找到来源:[/] {source}")
            return
        console.print(f"[bold]来源指标: {source}[/bold]")
        console.print(f"  请求数:     {stats['requests']}")
        console.print(f"  成功:       {stats['success']}")
        console.print(f"  失败:       {stats['failure']}")
        console.print(f"  成功率:     {stats['success_rate']}%")
        console.print(f"  平均延迟:   {stats['avg_latency_ms']}ms")
        console.print(f"  发现文章:   {stats['articles_found']}")
        console.print(f"  最后运行:   {stats['last_run']}")
        if stats.get('last_error'):
            console.print(f"  最后错误:   [red]{stats['last_error']}[/red]")
        return

    summary = mc.get_summary()
    console.print("[bold]抓取指标统计[/bold]\n")
    console.print(f"  总请求数:     {summary['total_requests']}")
    console.print(f"  成功数:       {summary['success_count']}")
    console.print(f"  失败数:       {summary['failure_count']}")
    console.print(f"  成功率:       [{'green' if summary['success_rate'] > 80 else 'yellow' if summary['success_rate'] > 50 else 'red'}]{summary['success_rate']}%[/]")
    console.print(f"  平均延迟:     {summary['avg_latency_ms']}ms")
    console.print(f"  来源数:       {summary['source_count']}")
    console.print(f"  总发现文章数: {summary['total_articles_found']}")

    last_hour = summary.get('last_hour')
    if last_hour:
        console.print(f"\n[bold]最近一小时:[/]")
        hr_success = last_hour['success']
        hr_total = last_hour['requests']
        hr_rate = round(hr_success / hr_total * 100, 1) if hr_total > 0 else 0
        console.print(f"  请求: {hr_total}, 成功率: {hr_rate}%, 文章: {last_hour.get('articles', 0)}")

    # 按来源列出
    source_stats = mc.get_all_source_stats()
    if source_stats:
        table = Table(title="各来源指标")
        table.add_column("来源", style="cyan")
        table.add_column("请求")
        table.add_column("成功率", justify="right")
        table.add_column("延迟", justify="right")
        table.add_column("文章", justify="right")
        for name, stats in sorted(source_stats.items()):
            table.add_row(
                name,
                str(stats['requests']),
                f"{stats['success_rate']}%",
                f"{stats['avg_latency_ms']}ms",
                str(stats['articles_found']),
            )
        console.print()
        console.print(table)


@click.command(name="config")
@click.argument("action", type=click.Choice(["show", "sources", "notifications"]))
def config_cmd(action):
    """查看配置信息"""

    if action == "show":
        cfg = Config.load()
        console.print("[bold]当前配置[/bold]")
        console.print(f"  应用名称:   {cfg.app_name}")
        console.print(f"  数据目录:   {cfg.data_dir}")
        console.print(f"  日志级别:   {cfg.log_level}")
        console.print(f"  请求超时:   {cfg.crawler.timeout}s")
        console.print(f"  重试次数:   {cfg.crawler.max_retries}")
        console.print(f"  相关阈值:   {cfg.filter.relevance_threshold}")
        console.print(f"  去重方式:   {cfg.filter.dedup_method}")
        console.print(f"  兴趣主题数: {len(cfg.interests.topics)}")

    elif action == "sources":
        sources = load_sources()
        for s in sources:
            status_str = "✅" if s.get("enabled") else "⛔"
            console.print(f"  {status_str} [{s['type']}] {s['name']} -> {s['url']}")

    elif action == "notifications":
        notif = Config.load().notifications
        console.print(f"  模式: {notif.default_mode}")
        console.print(f"  日报时间: {notif.digest_schedule}")
        for ch in notif.channels:
            enabled = "✅" if ch.enabled else "⛔"
            console.print(f"  {enabled} {ch.type} ({ch.name})")
