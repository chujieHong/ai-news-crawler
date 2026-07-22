# CLAUDE.md

## 项目概述

Python 学习与工具项目，多个独立功能模块，无框架依赖。

## 开发命令

```bash
python main.py                          # 入口（hello_world + add）
python calculator.py                    # 命令行计算器
python vision_tool.py images/<文件名>   # 多模态图片解析（当Read失败时用）
python fetch_page.py <网址>             # 通过Edge浏览器抓取动态网页
```

## AI 资讯爬虫系统

```bash
# 安装依赖
pip install -r requirements.txt

# 配置 API 密钥（编辑 .env 文件）
cp .env.example .env    # 然后编辑 .env 填入你的 Key

# 查看状态
python -m crawler                       # 系统概览

# 抓取
python -m crawler crawl                 # 运行所有数据源
python -m crawler crawl --source 36kr   # 只跑指定源

# 搜索与管理
python -m crawler search "GPT-5"        # 全文搜索
python -m crawler list sources          # 列出数据源
python -m crawler list articles --today # 今日文章
python -m crawler status                # 系统状态
python -m crawler digest                # 预览今日日报
python -m crawler digest --send         # 生成并发送日报

# 启动 API 服务（为前端准备）
uvicorn crawler.api.server:app --host 127.0.0.1 --port 8000

# 定时调度（保持终端运行）
python -c "from crawler.scheduler.manager import SchedulerManager; SchedulerManager().start(); input('按回车停止...')"
```

## 项目架构

```
crawler/                    # 爬虫主包
├── fetcher/                # 数据获取 (RSS/Web/Dynamic/API)
├── parser/                 # 内容提取 (trafilatura/BS4)
├── filter/                 # 去重+关键词+LLM评分
├── aggregator/             # 摘要+日报构建
├── llm/                    # LLM客户端 (DeepSeek+豆包)
├── notifier/               # 通知渠道 (Telegram/微信/钉钉)
├── scheduler/              # 定时调度
├── storage/                # SQLite数据层
├── api/                    # REST API（为前端预留）
└── cli/                    # 命令行工具
```

## 配置说明

- **供应商**: DeepSeek / 豆包（火山引擎）。DeepSeek 便宜，豆包支持多模态。
- **数据源配置**: 编辑 `config/sources.yaml` 增加/修改抓取源。
- **通知配置**: 编辑 `config/notifications.yaml` 启用通道。
- **兴趣配置**: 编辑 `config/config.yaml` 下的 `interests` 和 `keywords_include/exclude`。
- MCP 浏览器配置在项目根目录 `.mcp.json`，使用 Playwright + Edge。
- 终端输出中文时注意 GBK 编码：`.encode("gbk", errors="ignore")`

## 数据存储

所有数据在 `data/` 目录下：
- `crawler.db` — SQLite 数据库（含全文搜索索引）
- `state.json` — 调度状态
- `logs/` — 运行日志

## 用户偏好

- **Git 提交提醒**: 每次完成一个功能点后，提醒用户是否需要提交
- **语言偏好**: 用中文交流

## Git

- 用户名: `violet`
- 邮箱: `2280628443@qq.com`
