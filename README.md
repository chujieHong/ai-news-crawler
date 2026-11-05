# 🤖 AI 资讯爬虫系统

一个集 **定时抓取 · 智能过滤 · 全文搜索 · 可视化展示** 于一体的资讯聚合系统。

以 B 站视频为核心数据源，支持「标题 / 标签命中主题词」双重筛选、相关推荐递归扩展抓取；通过 LLM 做内容相关性评分与摘要，配合 Vue 前端提供仪表盘、文章管理、主题词管理、数据源管理等完整能力。内置云服务器一键部署脚本。

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=flat-square&logo=fastapi&logoColor=white)
![Vue](https://img.shields.io/badge/Vue-3.5-4FC08D?style=flat-square&logo=vue.js&logoColor=white)
![Vite](https://img.shields.io/badge/Vite-8-646CFF?style=flat-square&logo=vite&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-FTS5-003B57?style=flat-square&logo=sqlite&logoColor=white)
![APScheduler](https://img.shields.io/badge/APScheduler-3.10-990000?style=flat-square)

---

## ✨ 功能特性

| 类别 | 能力 |
|------|------|
| 🕐 **定时抓取** | APScheduler 驱动，全局可配爬取间隔（分钟），支持 cron 精确调度 |
| 🎯 **主题过滤** | 主题词 + 关键词白名单/黑名单双重预筛，运行时热更新 |
| 🏷️ **标签兜底** | B 站视频标题无主题词时，查询标签接口，**标签命中同等通过** |
| 🔗 **递归扩展** | 对命中视频抓取"相关推荐"，递归扩展符合条件的内容（深度 1 层） |
| 🧠 **LLM 理解** | DeepSeek / 豆包对内容做相关性评分、摘要生成、关键词提取 |
| 🔍 **全文搜索** | SQLite FTS5 全文索引，中文按词兜底 LIKE 搜索，拼音首字母索引 |
| 📊 **可视化** | Vue 3 前端：仪表盘、文章列表/详情、删除、主题词管理、数据源管理 |
| 📦 **一键部署** | 云服务器（Ubuntu）自动化部署脚本，systemd 守护开机自启 |
| 🛡️ **反风控** | B 站请求预热、接口调用限流预算、请求间隔控制 |

## 🔮 计划实现

按推荐优先级排序，规划中的功能：

| # | 功能 | 亮点 | 预估工作量 |
|---|------|------|-----------|
| 1 | 数据可视化面板 | 首页一眼看到价值 | 0.5~1 天 |
| 2 | 热点日历（热力图） | 视觉冲击，系统"活着" | 0.5 天 |
| 3 | AI 今日综述 | LLM 真落地 | 1 天 |
| 4 | B站热度数据 | 数据更有信息量 | 1 天 |
| 5 | 相似文章推荐 | 推荐系统雏形 | 1 天 |
| 6 | 爬虫健康面板 | 数据管道意识 | 0.5~1 天 |
| 7 | 关键词云 | 文本挖掘 + 可视化 | 0.5 天 |
| 8 | 通知推送 | 系统"活"起来 | 0.5 天 |
| 9 | 文章导出 | 面试现场产出成果表 | 0.5 天 |

- **1. 数据可视化面板** —— 首页图表区：近 30 天新增趋势折线、来源占比饼图、主题热度柱状。ECharts 实现，价值直给。
- **2. 热点日历（热力图）** —— GitHub 贡献图风格日历，过去 90 天每天一格，颜色深浅 = 当天收录量。视觉记忆点最强，证明系统每天在跑。
- **3. AI 今日综述** —— 每天用 LLM 聚合当日文章，生成 300 字「今日要闻综述」，前端电子报页面。复用现有 `aggregator/summarizer`。
- **4. B站热度数据** —— 抓取播放量/点赞/弹幕数，卡片展示、按热度排序。数据从文字升级为有信息量的数据。
- **5. 相似文章推荐** —— 文章详情页"你可能想看"，基于 SimHash/TF-IDF 相似度。推荐系统雏形。
- **6. 爬虫健康面板** —— 每个数据源：最近抓取时间、成功率、`-412` 风控次数、单轮耗时。数据管道意识。
- **7. 关键词云** —— 近期文章高频词词云（ECharts wordCloud），点词搜索。
- **8. 通知推送** —— 激活 Telegram/微信/钉钉 notifier，新文章实时推送。
- **9. 文章导出** —— 一键导出 CSV/Excel，面试现场可导成果表。

> 💡 展示建议：先做 1+2（可视化 + 热力图）让首页高级起来，再做 3（AI 综述）体现 LLM 落地，有余力做 6（健康面板）体现工程意识。

## 🏗️ 技术架构

```
┌─────────────────────────────────────────────────────────┐
│                        Vue 3 前端                        │
│  仪表盘 · 文章列表 · 数据源 · 主题词 · 设置 · 全文搜索      │
└──────────────────────────┬──────────────────────────────┘
                           │  REST API (nginx 反向代理)
┌──────────────────────────▼──────────────────────────────┐
│                    FastAPI 后端 (:8001)                   │
│  ├─ 文章 CRUD / 搜索 / 统计                               │
│  ├─ 数据源 / 主题词 / 设置 管理                           │
│  └─ 调度器控制（暂停/恢复/手动触发）                       │
└──────────────────────────┬──────────────────────────────┘
                           │  BackgroundScheduler
┌──────────────────────────▼──────────────────────────────┐
│                     爬虫调度流水线                        │
│  RSS · Web · API · Dynamic 四类源 → B站增强 → 关键词过滤    │
│  → LLM 评分 → 去重 → 落库                                 │
└──────────────────────────┬──────────────────────────────┘
                           │
                 ┌─────────▼─────────┐
                 │  SQLite + FTS5    │
                 │  crawler.db       │
                 └───────────────────┘
```

## 🔄 抓取工作流

```
定时触发
   │
   ▼
拉取数据源（RSS/Web/API/Dynamic）
   │
   ▼
B 站增强：相关推荐递归扩展（1 层）+ 标签兜底查询
   │
   ▼
关键词预筛（标题 或 标签 含主题词 → 通过）
   │
   ▼
LLM 相关性评分 + 摘要（可选，未配 Key 自动跳过）
   │
   ▼
去重（URL 精确 + SimHash 近似）
   │
   ▼
存储 → FTS5 全文索引 → 前端展示
```

## 🚀 快速开始

### 环境要求

- Python 3.10+
- Node.js 18+
- 可选：DeepSeek / 豆包 API Key（用于 LLM 过滤）

### 1. 启动后端

```bash
cd crawler
pip install -r requirements.txt

cp .env.example .env          # 编辑填入 DEEPSEEK_API_KEY
```

手动抓取一轮测试：

```bash
python -m crawler crawl --source 36kr_ai
```

启动 API 服务（内置定时调度器，随服务自动开始抓取）：

```bash
uvicorn crawler.api.server:app --host 127.0.0.1 --port 8001
```

> ⚠️ **注意：调度器二选一**。API 服务启动时会自动拉起定时调度器。
> 不要再另外跑根目录的 `run_scheduler.py`，否则两套调度器会重复抓取同一批源。

### 2. 启动前端

```bash
cd frontend
npm install
npm run dev                   # http://localhost:5173
```

浏览器打开 **http://localhost:5173** 即可使用。

## ⚙️ 数据源配置

数据源支持四种类型，定义在 `crawler/config/sources.yaml`（文档/兜底）与 `crawler/data/sources.json`（运行时优先）：

| 类型 | 说明 | 示例 |
|------|------|------|
| `rss` | RSS/Atom 订阅源 | 36kr、机器之心、OpenAI Blog |
| `web` | 静态网页（CSS 选择器） | GitHub Trending |
| `dynamic` | 动态页面（Playwright 渲染） | B 站搜索页、HuggingFace |
| `api` | JSON API | B 站搜索/相关推荐、HackerNews |

**B 站 API 源增强字段：**

```json
{
  "name": "b站_绝区零",
  "type": "api",
  "url": "https://api.bilibili.com/x/web-interface/search/type",
  "schedule": "*/10 * * * *",
  "api_params": {
    "warmup_url": "https://www.bilibili.com/",
    "query_params": { "search_type": "video", "keyword": "绝区零", "page_size": 30 },
    "data_path": "data.result",
    "related_api": "https://api.bilibili.com/x/web-interface/archive/related?aid={aid}",
    "related_max": 20,
    "tags_api": "https://api.bilibili.com/x/tag/archive/tags?aid={aid}",
    "tags_max": 30,
    "tags_delay": 2.0
  }
}
```

## 🖥️ 前端页面

| 路由 | 功能 |
|------|------|
| `/` | 仪表盘：搜索、统计、最近收录、爬虫开关 |
| `/articles` | 文章列表：分页、按来源/分类/主题筛选 |
| `/articles/:id` | 文章详情 |
| `/sources` | 数据源管理（增删） |
| `/topics` | 主题词管理（增删，热更新） |
| `/settings` | 设置：全局爬取间隔（分钟） |

## 🔌 API 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/v1/articles` | 文章列表（分页/筛选） |
| GET | `/api/v1/articles/search?q=` | 全文搜索 |
| GET | `/api/v1/articles/{id}` | 文章详情 |
| DELETE | `/api/v1/articles/{id}` | 删除文章 |
| POST | `/api/v1/articles/batch-delete` | 批量删除 |
| GET | `/api/v1/articles/topics` | 主题分组（拼音首字母索引） |
| GET / POST / DELETE | `/api/v1/sources` | 数据源管理 |
| GET | `/api/v1/stats` | 系统统计 |
| POST | `/api/v1/crawl/run` | 手动触发抓取 |
| GET / POST | `/api/v1/scheduler/status` `/toggle` | 调度器控制 |
| GET / POST / DELETE | `/api/v1/topics` | 主题词管理 |
| GET / PUT | `/api/v1/settings/crawl-interval` | 全局爬取间隔 |

## 🧠 B 站视频增强抓取

针对 B 站特有的三个增强能力：

1. **标签兜底筛选**：视频标题不含主题词时，调用 `x/tag/archive/tags` 获取完整标签，标签命中主题词即**与标题命中同等通过**；两者皆无则丢弃。接口调用有**每源每轮预算上限**，防触发风控。
2. **相关推荐递归扩展**：对命中主题词的视频，调用 `x/web-interface/archive/related` 抓取其相关推荐，再按标题/标签筛出更多符合条件的视频，大幅提升命中量。
3. **统一 URL 去重**：以 `av{aid}` 格式规范化链接，保证列表页与相关推荐、不同父视频之间精确去重，不重复入库。

## 📦 云服务器部署

内置一键部署方案（Ubuntu + nginx + systemd），详见 [`deploy/README.md`](deploy/README.md)：

```bash
# 本地打包
bash deploy/build_package.sh          # 生成 deploy.tar.gz

# 服务器上执行（需 root）
sudo bash deploy.sh                   # 装依赖 + 配 nginx + 注册开机自启
```

- 前端静态文件由 nginx 托管，`/api/` 反向代理到后端
- systemd 守护：崩溃自动重启、开机自启
- 3 个 B 站 API 源常驻运行，单进程内存占用 ~200MB

## 📁 目录结构

```
├── crawler/                    # 🐍 爬虫后端
│   ├── crawler/
│   │   ├── fetcher/            #   数据获取 (RSS/Web/Dynamic/API)
│   │   ├── filter/             #   关键词过滤 + LLM 评分 + 去重
│   │   ├── scheduler/          #   定时调度 (APScheduler)
│   │   ├── api/                #   FastAPI 接口
│   │   ├── storage/            #   SQLite 数据层 (FTS5)
│   │   └── llm/                #   DeepSeek / 豆包客户端
│   ├── config/                 #   ⚙️ 配置文件
│   └── data/                   #   💾 运行时数据 (gitignore)
├── frontend/                   # 🎨 Vue 3 前端
│   └── src/
│       ├── views/              #   页面组件
│       └── api/                #   API 封装
└── deploy/                     # 📦 云服务器部署包
```

## 🔑 环境变量

| 变量 | 必填 | 说明 |
|------|------|------|
| `DEEPSEEK_API_KEY` | 否 | DeepSeek API Key（LLM 过滤，未配则跳过） |
| `VOLCENGINE_API_KEY` | 否 | 豆包（火山引擎）API Key |
| `API_TOKEN` | 否 | 后端访问令牌（开发环境留空时仅允许本地回环访问；生产环境必填） |

## ❓ 常见问题

**Q：爬虫抓不到 B 站内容 / 日志出现 -412？**
A：`-412` 是 B 站风控。适当调大 `request_delay`、`tags_delay`、`related_delay`（单位秒），或减少源的数量。

**Q：DeepSeek API Key 填在哪里？**
A：复制 `crawler/.env.example` 为 `crawler/.env`，在 `DEEPSEEK_API_KEY=` 后填入你的 key 并保存。`.env` 已被 `.gitignore` 排除，**不会提交到仓库**，密钥安全；填好后重启后端生效。

**Q：需要配置 LLM 吗？**
A：不需要。未配置 API Key 时自动跳过 LLM 过滤，仅用关键词预筛，抓取功能完全正常。

**Q：数据存在哪里？**
A：SQLite 单文件 `crawler/data/crawler.db`，含 FTS5 全文索引，零配置、易备份迁移。

## 📄 License

[MIT](LICENSE)


## 可靠性与阅读管理（2026-11）

- 候选内容先持久化，再按单轮上限处理。剩余内容不会因提前去重而丢失；临时失败间隔 5 分钟、最多自动尝试 3 次，可从详情手动重新排队。
- URL 去重与指纹分别恢复；重复采集不修改首次收录时间。视频使用 URL 去重，避免通用简介导致误判。
- 摘要分为 ready / insufficient / unavailable / invalid / failed / pending；历史无效摘要保留原值供排查，但不作为有效摘要展示。
- 已读、收藏、稍后读及不感兴趣保存于 SQLite；全文搜索支持来源、主题和阅读视图组合筛选。
- 首页显示每个来源的最近轮次、最近成功、过滤计数、积压、重试上限，并每 30 秒刷新。
- API 使用数据目录锁保证单个调度器；启动时将上次未完成任务标记为中断。仍需单个 worker，未引入分布式任务系统。
- 升级为追加字段迁移，不删除既有资讯。首次升级前请备份 `crawler/data/`；部署脚本保留配置，并在覆盖代码前备份运行时数据。

后端安装使用锁文件：

```bash
cd crawler
pip install -r requirements.lock
python -m unittest discover -s tests -v
```

GitHub Actions 在 Windows / Linux 上执行离线回归测试与前端构建。需要更新依赖时先修改 `requirements.txt`，再用 `uv pip compile crawler/requirements.txt --universal --python-version 3.12 --output-file crawler/requirements.lock` 重新生成锁文件并验证。

### 生产访问边界

`APP_ENV=production` 强制配置 `API_TOKEN`，并拒绝公网明文 HTTP API 请求。nginx 必须终止 HTTPS，并向后端传递真实来源和协议；仅信任 loopback 的代理头。首次安装自动生成令牌，用户从服务器环境文件复制至前端设置页，不应将令牌提交到仓库。

HTTP 抓取只允许公网 HTTP/HTTPS 的 80/443 端口；每次跳转和 DNS 结果检查，实际套接字连接到已检查的 IP，响应最大 10MB。受保护抓取不支持转发代理；生产环境默认禁用没有独立网络隔离的 Playwright 动态抓取。需要这些高级能力时，应先部署隔离的抓取执行环境，不应直接放开网络限制。

测试和预览可以设置 `CRAWLER_DATA_DIR` 指向独立数据目录、`CRAWLER_SKIP_DOTENV=1` 跳过本机密钥、`CRAWLER_START_PAUSED=1` 暂停自动任务。不要对真实库运行删除或故障注入测试。
