# Fetch Page Skill

当用户想获取一个网页的内容时，使用此 Skill。

## 输入

- `url`: 网页地址

## 执行步骤

1. 自动安装 Playwright（如未安装）：`pip install playwright`
2. 运行 `python fetch_page.py <url>`
3. 解析输出，提取关键信息返回给用户

## 已知限制

- DeepSeek 代理不支持 vision，此 Skill 不适用于图片解析（可使用 `image_to_text.py`）
