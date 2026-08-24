"""包入口: python -m crawler [命令]

用法:
  python -m crawler                 # 查看状态
  python -m crawler crawl           # 执行全部抓取
  python -m crawler search <关键词>  # 搜索文章
  python -m crawler list sources    # 列出数据源
  python -m crawler status          # 系统状态
  python -m crawler digest          # 预览日报
"""

import sys
import logging

from crawler.cli.app import cli


def main():
    if len(sys.argv) <= 1:
        # 无参数时显示概览状态
        from crawler.config import Config
        config = Config.load()
        from crawler.storage.database import close_connection, get_connection
        conn = get_connection()
        total = conn.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
        today = conn.execute(
            "SELECT COUNT(*) FROM articles WHERE date(fetched_at, 'localtime') = date('now', 'localtime')"
        ).fetchone()[0]
        close_connection()

        print("AI News Monitor v0.1.0")
        print(f"  LLM提供商: {', '.join(config.llm.provider_order) or '未配置'}")
        print(f"  通知模式: {config.notifications.default_mode}")
        print(f"  文章总数: {total} (今日 {today})")
        print(" ")
        print(f"可用命令: python -m crawler crawl | search | list | status | digest")
        return

    # 有参数时走 CLI
    logging.basicConfig(level=logging.WARNING)  # 减少日志噪音
    cli()


if __name__ == "__main__":
    main()
