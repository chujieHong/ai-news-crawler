"""调度状态持久化 — 跟踪每个源的最后抓取位置。"""

import json
import logging
import threading
from typing import Optional

from crawler.constants import STATE_FILE

logger = logging.getLogger(__name__)


class SchedulerState:
    """管理每个数据源的最后抓取游标，支持增量抓取。

    线程安全：所有写操作通过 threading.Lock 序列化。
    """

    def __init__(self, state_file: Optional[str] = None):
        self.state_file = state_file or str(STATE_FILE)
        self._lock = threading.Lock()
        self._data: dict = self._load()

    def _load(self) -> dict:
        try:
            with open(self.state_file, encoding="utf-8") as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return {"cursors": {}, "last_runs": {}}

    def _save(self):
        with self._lock:
            with open(self.state_file, "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False, indent=2)

    def get_cursor(self, source_name: str) -> str:
        """获取某来源的游标（最后一条已抓取文章的标识）。"""
        return self._data.get("cursors", {}).get(source_name, "")

    def set_cursor(self, source_name: str, cursor: str):
        """更新某来源的游标。"""
        self._data.setdefault("cursors", {})[source_name] = cursor
        self._save()

    def get_last_run(self, source_name: str) -> str:
        return self._data.get("last_runs", {}).get(source_name, "")

    def set_last_run(self, source_name: str, timestamp: str):
        self._data.setdefault("last_runs", {})[source_name] = timestamp
        self._save()
