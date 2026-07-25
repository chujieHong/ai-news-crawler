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
        self._paused = False
        self.scheduler = BackgroundScheduler(
            daemon=True,
            job_defaults={
                "coalesce": True,       # 错过执行的合并为一次
                "max_instances": 1,     # 同一时间不重复执行
                "misfire_grace_time": 600,  # 错过执行后 10 分钟内可补执行
            },
        )

    # ---- 主题词管理 ----

    def get_topics(self) -> list[str]:
        """获取当前主题词列表。"""
        return list(self.config.interests.topics)

    def update_topics(self, topics: list[str]) -> None:
        """完整替换主题词列表（持久化 + 运行时更新）。"""
        Config.save_topics(topics)
        self.config.interests.topics = topics
        self.pipeline.llm_filter.update_interests(topics)
        logger.info(f"主题词已更新: {topics}")

    def add_topic(self, topic: str) -> list[str]:
        """添加单个主题词，返回更新后的完整列表。"""
        current = self.get_topics()
        topic = topic.strip()
        if not topic or topic in current:
            return current
        current.append(topic)
        self.update_topics(current)
        return current

    def remove_topic(self, topic: str) -> list[str]:
        """移除单个主题词，返回更新后的完整列表。"""
        current = self.get_topics()
        if topic not in current:
            return current
        current.remove(topic)
        self.update_topics(current)
        return current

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

    @property
    def is_paused(self) -> bool:
        """调度器是否已暂停。"""
        return self._paused

    def pause(self):
        """暂停所有定时任务。"""
        if self.scheduler.running and not self._paused:
            self.scheduler.pause()
            self._paused = True
            logger.info("调度器已暂停")
            return True
        return False

    def resume(self):
        """恢复所有定时任务。"""
        if self.scheduler.running and self._paused:
            self.scheduler.resume()
            self._paused = False
            logger.info("调度器已恢复")
            return True
        return False

    def stop(self):
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)
            logger.info("调度器已停止")
