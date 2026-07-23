"""Click CLI 应用 — 命令行管理爬虫系统。"""

import logging

import click

from crawler.cli.commands import (
    crawl, search, list_cmd, status, digest, metrics, config_cmd, query,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


@click.group()
def cli():
    """AI 资讯爬虫系统 — 命令行管理工具"""


cli.add_command(crawl)
cli.add_command(search)
cli.add_command(list_cmd)
cli.add_command(status)
cli.add_command(digest)
cli.add_command(config_cmd)
cli.add_command(metrics)
cli.add_command(query)


if __name__ == "__main__":
    cli()
