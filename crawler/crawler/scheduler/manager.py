"""定时任务管理器 — 使用 APScheduler 驱动定时抓取。"""

import logging
import os
from datetime import datetime
from typing import Optional

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from crawler.config import Config, load_sources, save_sources, synchronized_config
from crawler.scheduler.pipeline import CrawlPipeline
from crawler.storage.models import CrawlSource

logger = logging.getLogger(__name__)


class SchedulerManager:
    """管理定时抓取任务。"""

    def __init__(self, config: Optional[Config] = None):
        self.config = config or Config.load()
        self.pipeline = CrawlPipeline(self.config)
        self._paused = False
        self.scheduler = BackgroundScheduler(
            daemon=True,
            job_defaults={
                "coalesce": True,  # 错过执行的合并为一次
                "max_instances": 1,  # 同一时间不重复执行
                "misfire_grace_time": 600,  # 错过执行后 10 分钟内可补执行
            },
        )

    # ---- 主题词管理 ----

    def get_topics(self) -> list[str]:
        """获取当前主题词列表。"""
        return list(self.config.interests.topics)

    @synchronized_config
    def update_topics(self, topics: list[str]) -> None:
        """完整替换主题词列表（持久化 + 运行时更新）。"""
        Config.save_topics(topics)
        self.config.interests.topics = topics
        self.pipeline.update_interests(topics)
        logger.info(f"主题词已更新: {topics}")

    @synchronized_config
    def add_topic(self, topic: str) -> list[str]:
        """添加单个主题词，返回更新后的完整列表。"""
        current = self.get_topics()
        topic = topic.strip()
        if not topic or topic in current:
            return current
        current.append(topic)
        self.update_topics(current)
        return current

    @synchronized_config
    def remove_topic(self, topic: str) -> list[str]:
        """移除单个主题词，返回更新后的完整列表。"""
        current = self.get_topics()
        if topic not in current:
            return current
        current.remove(topic)
        self.update_topics(current)
        return current

    # ---- 数据源管理 ----

    def get_sources(self) -> list[dict]:
        """获取当前数据源列表。"""
        return load_sources()

    @synchronized_config
    def add_source(self, source_data: dict) -> list[dict]:
        """添加一个数据源，返回更新后的完整列表。"""
        current = self.get_sources()
        name = source_data.get("name", "").strip()
        if not name:
            raise ValueError("数据源名称不能为空")
        # 检查重名
        if any(s.get("name") == name for s in current):
            raise ValueError(f"数据源「{name}」已存在")
        # 设置默认值
        source = dict(source_data)
        source["name"] = name
        source.setdefault("type", "rss")
        source.setdefault("enabled", True)
        source.setdefault("schedule", "*/5 * * * *")
        validated = CrawlSource(**source)
        # Validate cron even when a global interval currently overrides it.
        CronTrigger.from_crontab(validated.schedule)
        if validated.type.value == "dynamic" and os.getenv("APP_ENV") == "production":
            raise ValueError("生产环境暂不支持未隔离网络的动态网页来源")
        source = validated.model_dump(mode="json")
        self._reschedule_source(source)
        try:
            save_sources(current + [source])
        except Exception:
            job_id = f"crawl_{name}"
            if self.scheduler.get_job(job_id):
                self.scheduler.remove_job(job_id)
            raise
        current.append(source)
        logger.info(f"数据源已添加: {name}")
        return current

    @synchronized_config
    def remove_source(self, name: str) -> list[dict]:
        """移除一个数据源，返回更新后的完整列表。"""
        current = self.get_sources()
        filtered = [s for s in current if s.get("name") != name]
        if len(filtered) == len(current):
            raise ValueError(f"数据源「{name}」不存在")
        save_sources(filtered)
        # 移除对应的调度任务
        job_id = f"crawl_{name}"
        if self.scheduler.get_job(job_id):
            self.scheduler.remove_job(job_id)
            logger.info(f"已移除调度任务: {name}")
        logger.info(f"数据源已移除: {name}")
        return filtered

    @synchronized_config
    def update_source_filter(self, name: str, filter_config: dict) -> list[dict]:
        """更新指定数据源的 api_params.filter（B 站热度区间筛选）。

        filter_config 为空 dict 时移除已有的 filter 配置。只改配置，
        不涉及调度任务，下次抓取自动生效。返回更新后的完整列表。
        """
        current = self.get_sources()
        found = None
        for s in current:
            if s.get("name") == name:
                found = s
                break
        if not found:
            raise ValueError(f"数据源「{name}」不存在")
        api_params = found.setdefault("api_params", {})
        if filter_config:
            api_params["filter"] = filter_config
        else:
            api_params.pop("filter", None)
        save_sources(current)
        logger.info(f"数据源筛选已更新: {name}")
        return current

    # ---- 爬取间隔设置 ----

    def get_crawl_interval(self) -> Optional[int]:
        """获取全局爬取间隔（分钟）；未设置返回 None。"""
        return self._get_crawl_interval()

    @synchronized_config
    def set_crawl_interval(self, minutes: int) -> int:
        """设置全局爬取间隔（分钟），保存并重新调度所有启用的源。

        设置间隔后，所有源的定时任务统一改为「每 N 分钟」触发一次；
        未设置则沿用各源自身的 cron schedule。
        """
        minutes = max(int(minutes), 1)
        Config.save_settings({"crawl_interval_minutes": minutes})
        # 重新调度所有启用的源
        for s in load_sources():
            if s.get("enabled", True):
                self._reschedule_source(s)
        logger.info(f"全局爬取间隔已更新: {minutes} 分钟")
        return minutes

    def _get_crawl_interval(self) -> Optional[int]:
        """读取已保存的全局爬取间隔；未设置返回 None。"""
        settings = Config.load_settings()
        minutes = settings.get("crawl_interval_minutes")
        if isinstance(minutes, (int, float)) and minutes >= 1:
            return int(minutes)
        return None

    def _get_trigger(self, source: CrawlSource):
        """根据全局间隔设置决定数据源调度触发器。

        设置了全局爬取间隔时所有源统一用 IntervalTrigger；
        否则回退到源自身的 cron schedule。
        """
        minutes = self._get_crawl_interval()
        if minutes:
            return IntervalTrigger(minutes=minutes)
        return CronTrigger.from_crontab(source.schedule)

    def _reschedule_source(self, source_data: dict) -> None:
        """为单个数据源添加或更新调度任务。"""
        if not source_data.get("enabled", True):
            return
        source = CrawlSource(**source_data)
        job_id = f"crawl_{source.name}"
        # 添加新任务
        self.scheduler.add_job(
            func=self._crawl_source,
            trigger=self._get_trigger(source),
            args=[source],
            id=job_id,
            name=f"抓取: {source.name}",
            replace_existing=True,
        )
        logger.info(f"已调度: {source.name} ({source.schedule})")

    def start(self):
        """启动所有定时任务。"""
        sources_data = load_sources()
        for s in sources_data:
            if not s.get("enabled", True):
                continue

            source = CrawlSource(**s)
            self.scheduler.add_job(
                func=self._crawl_source,
                trigger=self._get_trigger(source),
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

        self._paused = os.getenv("CRAWLER_START_PAUSED") == "1"
        self.scheduler.start(paused=self._paused)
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
        # 释放 fetcher HTTP 连接池与数据库连接，避免 uvicorn 重启时泄漏
        try:
            self.pipeline.close()
        except Exception:
            pass
