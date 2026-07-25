"""抓取监控指标采集器 — 记录请求量、成功率、延迟、来源状态。

数据持久化到 JSON 文件，保留逐小时明细（默认7天）。
"""

import json
import os
import time
import threading
import logging
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class MetricsCollector:
    """抓取指标采集器。

    跟踪维度:
    - 总请求数、成功数、失败数、平均延迟
    - 按来源统计（请求数、成功率、文章发现数、最后运行时间等）
    - 逐小时聚合（保留 N 小时）
    - 运行历史摘要
    """

    def __init__(self, file_path: str = "./data/metrics.json", retention_hours: int = 168):
        self.file_path = Path(file_path)
        self.retention_hours = retention_hours
        self._lock = threading.Lock()
        self._metrics = self._load()

    # ------------------------------------------------------------------
    # 公开 API
    # ------------------------------------------------------------------

    def record_request(self, source: str, success: bool, latency_ms: float,
                       articles_count: int = 0, error: str = ""):
        """记录一次请求结果。线程安全。"""
        with self._lock:
            self._record_request_locked(source, success, latency_ms, articles_count, error)
            self._save()

    def _record_request_locked(self, source: str, success: bool, latency_ms: float,
                                articles_count: int = 0, error: str = ""):
        """record_request 的加锁内部实现（已持有锁时调用）。"""
        now = time.time()
        hour_key = datetime.now().strftime("%Y-%m-%dT%H:00:00")

        self._metrics["total_requests"] += 1
        if success:
            self._metrics["success_count"] += 1
        else:
            self._metrics["failure_count"] += 1
        self._metrics["total_latency_ms"] += latency_ms

        # 按来源统计
        src = self._metrics["sources"].setdefault(source, {
            "requests": 0, "success": 0, "failure": 0,
            "total_latency_ms": 0, "articles_found": 0,
            "last_run": "", "last_error": "",
        })
        src["requests"] += 1
        if success:
            src["success"] += 1
        else:
            src["failure"] += 1
        src["total_latency_ms"] += latency_ms
        src["articles_found"] += articles_count
        src["last_run"] = datetime.now().isoformat()
        if error:
            src["last_error"] = error[:200]

        # 逐小时明细
        hourly = self._metrics["hourly"]
        if hourly and hourly[-1]["timestamp"] == hour_key:
            h = hourly[-1]
        else:
            h = {"timestamp": hour_key, "requests": 0, "success": 0,
                 "failure": 0, "total_latency_ms": 0, "articles": 0}
            hourly.append(h)

        h["requests"] += 1
        if success:
            h["success"] += 1
        else:
            h["failure"] += 1
        h["total_latency_ms"] += latency_ms
        h["articles"] += articles_count

        # 清理过期明细
        self._prune_hourly()

    def record_error(self, source: str, error: str):
        """快捷记录一次失败。"""
        self.record_request(source=source, success=False, latency_ms=0, error=str(error)[:200])

    def get_summary(self) -> dict:
        """获取总体统计摘要。"""
        m = self._metrics
        total = m["total_requests"]
        success_rate = (m["success_count"] / total * 100) if total > 0 else 0
        avg_latency = (m["total_latency_ms"] / m["success_count"]) if m["success_count"] > 0 else 0

        return {
            "total_requests": total,
            "success_count": m["success_count"],
            "failure_count": m["failure_count"],
            "success_rate": round(success_rate, 1),
            "avg_latency_ms": round(avg_latency, 1),
            "source_count": len(m["sources"]),
            "total_articles_found": sum(
                s["articles_found"] for s in m["sources"].values()
            ),
            "last_hour": m["hourly"][-1] if m["hourly"] else None,
            "uptime_hours": round(
                (m["hourly"][-1]["timestamp"] != m["hourly"][0]["timestamp"]) * len(m["hourly"])
                if len(m["hourly"]) > 1 else 1, 1
            ),
        }

    def get_source_stats(self, source: str) -> Optional[dict]:
        """获取特定来源的统计。"""
        raw = self._metrics["sources"].get(source)
        if not raw:
            return None
        total = raw["requests"]
        return {
            **raw,
            "success_rate": round(raw["success"] / total * 100, 1) if total > 0 else 0,
            "avg_latency_ms": round(raw["total_latency_ms"] / raw["success"], 1)
            if raw["success"] > 0 else 0,
        }

    def get_all_source_stats(self) -> dict[str, dict]:
        """获取所有来源的统计。"""
        return {
            name: self.get_source_stats(name)
            for name in self._metrics["sources"]
        }

    def reset(self):
        """重置所有指标。线程安全。"""
        with self._lock:
            self._metrics = self._empty()
            self._save()

    # ------------------------------------------------------------------
    # 内部方法
    # ------------------------------------------------------------------

    @staticmethod
    def _empty() -> dict:
        return {
            "total_requests": 0,
            "success_count": 0,
            "failure_count": 0,
            "total_latency_ms": 0,
            "sources": {},
            "hourly": [],
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
        }

    def _load(self) -> dict:
        if self.file_path.exists():
            try:
                with open(self.file_path, encoding="utf-8") as f:
                    data = json.load(f)
                    # 兼容旧格式
                    if "sources" not in data:
                        data["sources"] = {}
                    if "hourly" not in data:
                        data["hourly"] = []
                    return data
            except (json.JSONDecodeError, OSError) as e:
                logger.warning(f"指标文件读取失败，重置: {e}")
        return self._empty()

    def _save(self):
        """保存指标到 JSON 文件。"""
        self._metrics["updated_at"] = datetime.now().isoformat()
        try:
            self.file_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.file_path, "w", encoding="utf-8") as f:
                json.dump(self._metrics, f, ensure_ascii=False, indent=2)
        except OSError as e:
            logger.error(f"指标保存失败: {e}")

    def _prune_hourly(self):
        """清理超出保留时长的逐小时明细。"""
        cutoff = datetime.now() - timedelta(hours=self.retention_hours)
        cutoff_key = cutoff.strftime("%Y-%m-%dT%H:00:00")
        self._metrics["hourly"] = [
            h for h in self._metrics["hourly"]
            if h["timestamp"] >= cutoff_key
        ]
