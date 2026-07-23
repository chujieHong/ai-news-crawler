"""
通过 Playwright 驱动 Edge 浏览器访问网页并提取内容。
用法: python fetch_page.py <网址> [可选CSS选择器]
"""

import sys
from playwright.sync_api import sync_playwright


def fetch_page(url: str, selector: str | None = None) -> str:
    """用 Edge 浏览器打开网页，等待加载完成后返回页面文本"""
    with sync_playwright() as p:
        # 使用系统自带的 Edge 浏览器
        browser = p.chromium.launch(
            channel="msedge",
            headless=True,  # 无头模式，不弹出窗口
        )
        page = browser.new_page()

        try:
            print(f"正在用 Edge 打开: {url}")
            page.goto(url, wait_until="networkidle", timeout=30000)

            if selector:
                # 只提取指定区域
                element = page.locator(selector).first
                text = element.inner_text()
            else:
                # 提取整个页面文本
                text = page.inner_text("body")

            browser.close()
            return text

        except Exception as e:
            browser.close()
            return f"访问失败: {e}"


def main():
    if len(sys.argv) < 2:
        print("用法: python fetch_page.py <网址> [可选CSS选择器]")
        print('示例: python fetch_page.py https://www.bilibili.com')
        print('      python fetch_page.py https://example.com "article"')
        sys.exit(1)

    url = sys.argv[1]
    # 自动补全协议
    if not url.startswith("http"):
        url = "https://" + url

    selector = sys.argv[2] if len(sys.argv) > 2 else None

    text = fetch_page(url, selector)

    # 过滤掉终端 GBK 不支持的字符（如 emoji）
    safe_text = text.encode("gbk", errors="ignore").decode("gbk")

    print("-" * 50)
    print(safe_text[:3000])  # 限制输出长度，避免刷屏
    if len(text) > 3000:
        print(f"\n... (共 {len(text)} 字符，已截断)")
    print("-" * 50)


if __name__ == "__main__":
    main()
