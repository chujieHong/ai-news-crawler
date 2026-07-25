"""独立调度器 — 与 API 服务解耦，按 sources.yaml 定时抓取。"""
import sys, os

# 将 crawler/ 目录加入路径（包目录在 d:\develop\ai\crawler\crawler\）
PKG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'crawler')
if PKG_DIR not in sys.path:
    sys.path.insert(0, PKG_DIR)

import logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    handlers=[logging.StreamHandler()],
)

from crawler.scheduler.manager import SchedulerManager

if __name__ == "__main__":
    print("=" * 50)
    print("独立调度器启动")
    print(f"包路径: {PKG_DIR}")
    print("按 Ctrl+C 停止")
    print("=" * 50)

    sched = SchedulerManager()
    sched.start()

    try:
        import time
        while True:
            time.sleep(10)
    except KeyboardInterrupt:
        print("\n停止调度器...")
        sched.stop()
        print("调度器已停止")
