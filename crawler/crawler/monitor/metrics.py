"""抓取监控指标采集器 — 读写统一改为基于 crawl_runs 表。

历史变更：
- 旧实现把数据写到 data/metrics.json，APScheduler 高频写有 IO 风险
- 新实现把每轮抓取写 crawl_runs（由 pipeline.run_source 调用），
  本类只做读取聚合（按小时 / 按源 / 总体），零写入
- 公共方法签名与旧版完全一致：pipeline.py 与 commands.py 不需要改动

迁移说明：
- data/metrics.json 不再被读取，写入时会被忽略
- 旧数据没有 source→error_code 细节，价值有限，本次不迁移
"""
import logging
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from crawler.storage.database import get_connection
from crawler.storage.models import ErrorCode
from crawler.storage.repository import CrawlRunsRepository

logger = logging.getLogger(__name__)


class MetricsCollector:
    """抓取指标采集器（读端）。

    跟踪维度:
    - 总请求数、成功数、失败数、平均延迟
    - 按来源统计（请求数、成功率、文章发现数、最后运行时间等）
    - 逐小时聚合（保留 N 小时）
    - 运行历史摘要

    注：实际抓取元数据由 pipeline 写入 crawl_runs 表，本类只读。
    """

    def __init__(self, file_path: str = "./data/metrics.json", retention_hours: int = 168):
        # 保留参数 file_path 仅为向后兼容（pipeline 构造时传）
        # 实际数据来源是 SQLite crawl_runs
        self.file_path = Path(file_path)
        self.retention_hours = retention_hours
        self._runs = CrawlRunsRepository()

    # ------------------------------------------------------------------
    # 写 API（保持旧签名，但仅写 crawl_runs 的占位行；详见 pipeline）
    # ------------------------------------------------------------------

    def record_request(self, source: str, success: bool, latency_ms: float,
                       articles_count: int = 0, error: str = ""):
        """兼容旧调用。

        注意：实际写入已迁移到 pipeline.run_source（CrawlRunsRepository）。
        此方法保留为 no-op，避免误用导致数据双写。返回时打 WARNING。
        """
        logger.debug(
            "MetricsCollector.record_request 已弃用直接调用，"
            "请通过 pipeline.run_source 走 crawl_runs 表。source=%s",
            source,
        )

    def record_error(self, source: str, error: str):
        """兼容旧调用。实际写操作由 pipeline 负责（finish_failed）。"""
        logger.debug(
            "MetricsCollector.record_error 已弃用直接调用，请通过 pipeline.run_source。"
        )

    # ------------------------------------------------------------------
    # 读 API — 全部走 crawl_runs SQL 聚合
    # ------------------------------------------------------------------

    def get_summary(self) -> dict:
        """获取总体统计摘要。"""
        conn = get_connection()
        row = conn.execute(
            """SELECT
                 COUNT(*) AS total,
                 SUM(CASE WHEN status = 'success' THEN 1 ELSE 0 END) AS success,
                 SUM(CASE WHEN status = 'failed'  THEN 1 ELSE 0 END) AS failed,
                 SUM(CASE WHEN status = 'partial' THEN 1 ELSE 0 END) AS partial,
                 COALESCE(AVG(duration_ms), 0) AS avg_latency
               FROM crawl_runs
               WHERE status != 'running'"""
        ).fetchone()

        total = row["total"] or 0
        success = row["success"] or 0
        failed = row["failed"] or 0
        partial = row["partial"] or 0
        success_rate = (success / total * 100) if total > 0 else 0

        # 文章总数
        arts_row = conn.execute(
            "SELECT COALESCE(SUM(articles_new), 0) AS a FROM crawl_runs"
        ).fetchone()

        # 源数（distinct）
        src_row = conn.execute(
            "SELECT COUNT(DISTINCT source_name) AS s FROM crawl_runs"
        ).fetchone()

        # 最近一小时
        last_hour = self._get_last_hour_dict()

        return {
            "total_requests": total,
            "success_count": success,
            "failure_count": failed,
            "partial_count": partial,
            "success_rate": round(success_rate, 1),
            "avg_latency_ms": round(row["avg_latency"] or 0, 1),
            "source_count": src_row["s"] or 0,
            "total_articles_found": arts_row["a"] or 0,
            "last_hour": last_hour,
            "uptime_hours": self._uptime_hours(),
        }

    def get_source_stats(self, source: str) -> Optional[dict]:
        """获取特定来源的统计。"""
        conn = get_connection()
        row = conn.execute(
            """SELECT
                 COUNT(*) AS requests,
                 SUM(CASE WHEN status = 'success' THEN 1 ELSE 0 END) AS success,
                 SUM(CASE WHEN status = 'failed'  THEN 1 ELSE 0 END) AS failure,
                 SUM(CASE WHEN status = 'partial' THEN 1 ELSE 0 END) AS partial,
                 COALESCE(SUM(articles_new), 0) AS articles_found,
                 COALESCE(AVG(duration_ms), 0) AS avg_latency,
                 MAX(started_at) AS last_run,
                 (SELECT error_message FROM crawl_runs
                    WHERE source_name = ? AND status = 'failed'
                    ORDER BY started_at DESC LIMIT 1) AS last_error
               FROM crawl_runs
               WHERE source_name = ? AND status != 'running'""",
            (source, source),
        ).fetchone()

        requests = row["requests"] or 0
        if requests == 0:
            # 该源还没有任何完成的 run
            # 但如果只有 running 记录，仍返回 0 统计
            running_row = conn.execute(
                "SELECT COUNT(*) AS n FROM crawl_runs WHERE source_name = ?",
                (source,),
            ).fetchone()
            if not running_row or running_row["n"] == 0:
                return None

        success = row["success"] or 0
        failure = row["failure"] or 0
        success_rate = (success / requests * 100) if requests > 0 else 0

        return {
            "requests": requests,
            "success": success,
            "failure": failure,
            "partial": row["partial"] or 0,
            "articles_found": row["articles_found"] or 0,
            "avg_latency_ms": round(row["avg_latency"] or 0, 1),
            "success_rate": round(success_rate, 1),
            "last_run": row["last_run"] or "",
            "last_error": row["last_error"] or "",
        }

    def get_all_source_stats(self) -> dict[str, dict]:
        """获取所有来源的统计。"""
        conn = get_connection()
        rows = conn.execute(
            """SELECT DISTINCT source_name FROM crawl_runs ORDER BY source_name"""
        ).fetchall()
        return {r["source_name"]: self.get_source_stats(r["source_name"])
                for r in rows if self.get_source_stats(r["source_name"])}

    def reset(self):
        """重置所有指标 = 清空 crawl_runs 表。"""
        conn = get_connection()
        conn.execute("DELETE FROM crawl_runs")
        conn.commit()
        logger.warning("MetricsCollector.reset() 已清空 crawl_runs 表")

    # ------------------------------------------------------------------
    # 内部方法
    # ------------------------------------------------------------------

    def _get_last_hour_dict(self) -> Optional[dict]:
        """最近 1 小时的聚合（与旧版格式兼容）。"""
        conn = get_connection()
        row = conn.execute(
            """SELECT
                 COUNT(*) AS requests,
                 SUM(CASE WHEN status = 'success' THEN 1 ELSE 0 END) AS success,
                 SUM(CASE WHEN status = 'failed'  THEN 1 ELSE 0 END) AS failure,
                 COALESCE(SUM(articles_new), 0) AS articles
               FROM crawl_runs
               WHERE started_at >= datetime('now', '-1 hour')
                 AND status != 'running'"""
        ).fetchone()
        requests = row["requests"] or 0
        if requests == 0:
            return None
        return {
            "timestamp": datetime.now().strftime("%Y-%m-%dT%H:00:00"),
            "requests": requests,
            "success": row["success"] or 0,
            "failure": row["failure"] or 0,
            "articles": row["articles"] or 0,
        }

    def _uptime_hours(self) -> float:
        """从最早一条 crawl_runs 到现在的运行小时数。"""
        conn = get_connection()
        row = conn.execute(
            "SELECT MIN(started_at) AS first, MAX(started_at) AS last FROM crawl_runs"
        ).fetchone()
        if not row or not row["first"] or not row["last"]:
            return 0.0
        first = datetime.fromisoformat(row["first"])
        last = datetime.fromisoformat(row["last"])
        delta = (last - first).total_seconds() / 3600
        return round(max(delta, 0.0), 1)
