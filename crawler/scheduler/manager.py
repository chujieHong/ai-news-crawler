"""定时任务管理器 — 使用 APScheduler 驱动定时抓取。"""

import logging
from datetime import datetime
from typing import Optional

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from crawler.config import Config, load_sources
from crawler.scheduler.pipeline import CrawlPipeline
from crawler.storage.models import CrawlSource

logger = logging.getLogger(__name__)


class SchedulerManager:
    """管理定时抓取任务。"""

    def __init__(self, config: Optional[Config] = None):
        self.config = config or Config.load()
        self.pipeline = CrawlPipeline(config)
        self.scheduler = BackgroundScheduler(
            daemon=True,
            job_defaults={
                "coalesce": True,       # 错过执行的合并为一次
                "max_instances": 1,     # 同一时间不重复执行
                "misfire_grace_time": 600,  # 错过执行后 10 分钟内可补执行
            },
        )

    def start(self):
        """启动所有定时任务。"""
        sources_data = load_sources()
        for s in sources_data:
            if not s.get("enabled", True):
                continue

            source = CrawlSource(**s)
            self.scheduler.add_job(
                func=self._crawl_source,
                trigger=CronTrigger.from_crontab(source.schedule),
                args=[source],
                id=f"crawl_{source.name}",
                name=f"抓取: {source.name}",
                replace_existing=True,
            )
            logger.info(f"已调度: {source.name} ({source.schedule})")

        # 日报任务
        digest_schedule = self.config.notifications.digest_schedule
        if digest_schedule:
            self.scheduler.add_job(
                func=self._send_digest,
                trigger=CronTrigger.from_crontab(digest_schedule),
                id="daily_digest",
                name="发送日报",
                replace_existing=True,
            )
            logger.info(f"日报已调度: {digest_schedule}")

        self.scheduler.start()
        logger.info("调度器已启动")

    def _crawl_source(self, source: CrawlSource):
        logger.info(f"[定时] 开始抓取: {source.name}")
        try:
            count = self.pipeline.run_source(source)
            logger.info(f"[定时] {source.name}: 完成 {count} 篇")
        except Exception as e:
            logger.error(f"[定时] {source.name} 失败: {e}")

    def _send_digest(self):
        logger.info("[定时] 开始发送日报")
        try:
            self.pipeline.build_and_send_digest()
            logger.info("[定时] 日报发送完成")
        except Exception as e:
            logger.error(f"[定时] 日报发送失败: {e}")

    def stop(self):
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)
            logger.info("调度器已停止")
