# Fetch Command

使用 `fetch_page.py` 脚本通过本地 Edge 浏览器抓取动态网页内容。

## 使用方式

当用户说"抓取 <网址>"、"打开 <网址>看看"、"帮我看看 <网址> 有什么"时，执行：

```bash
python fetch_page.py <网址>
```

## 注意事项

- 需要安装 Playwright：`pip install playwright`
- 目标网页可能很大，结果会自动截断
- 支持指定 CSS 选择器定位特定区域：`python fetch_page.py <网址> "选择器"`
