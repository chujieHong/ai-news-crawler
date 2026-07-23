"""
简单演示实时查询功能
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from crawler.realtime.search import RealtimeSearcher


def demo():
    print("=== 实时查询演示 ===")
    print()
    query = "AI"
    print(f"查询关键词: {query}")
    print()

    searcher = RealtimeSearcher()
    results = searcher.search(query, max_per_engine=3)

    print(f"找到 {len(results)} 条结果")
    print()
    for idx, r in enumerate(results, 1):
        print(f"{idx}. [{r.source}]")
        print(f"   {r.title}")
        print(f"   {r.url}")
        print()


if __name__ == "__main__":
    demo()
