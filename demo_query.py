"""
简单演示实时查询功能
"""
from crawler.realtime.search import RealtimeSearcher, SearchTarget

def demo():
    # 先测试一个简单能用的配置
    targets = [
        SearchTarget(
            name="HackerNews",
            url="https://news.ycombinator.com/",
            type="web",
        ),
        SearchTarget(
            name="GitHub",
            url="https://github.com/trending",
            type="web",
        ),
    ]

    print("=== 实时查询演示 ===")
    print()
    query = "AI"
    print(f"查询关键词: {query}")
    print()

    searcher = RealtimeSearcher(targets)
    results = searcher.search(query, max_per_site=3)

    print(f"找到 {len(results)} 条结果")
    print()
    for idx, r in enumerate(results, 1):
        print(f"{idx}. [{r.source}]")
        print(f"   {r.title}")
        print(f"   {r.url}")
        print()


if __name__ == "__main__":
    demo()
