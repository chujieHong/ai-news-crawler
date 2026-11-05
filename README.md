# Crawler

以个人兴趣为中心的资讯采集与阅读管理工具。

从 RSS、网页和 JSON API 持续发现内容，按主题筛选，在一个界面中完成搜索、阅读、收藏和稍后处理。项目针对 B 站视频提供标签兜底、相关推荐扩展和热度筛选，也可通过配置关注 AI 资讯、技术动态等其他主题。

**Python · FastAPI · APScheduler · SQLite / FTS5 · Vue 3 · Vite 8**

[快速开始](#快速开始) · [功能说明](#功能说明) · [配置](#配置) · [部署](#部署) · [开发与验证](#开发与验证) · [已知限制](#已知限制)

## 功能说明

| 能力 | 当前实现 |
| --- | --- |
| 持续采集 | 支持 RSS、静态网页、JSON API，以及开发环境下的 Playwright 动态网页采集；按 Cron 或全局分钟间隔调度 |
| 兴趣筛选 | 主题词与关键词规则预筛；主题词可在页面中管理，保存后更新运行时过滤器 |
| B 站增强 | 标题或标签命中、相关推荐扩展一层；按接口提供的播放、点赞、投币、收藏数据筛选 |
| 可选 AI 处理 | DeepSeek / 豆包提供相关性评分与摘要；没有模型密钥时仍可采集、搜索和阅读 |
| 搜索与阅读 | 全文搜索、来源和主题组合筛选；已读、收藏、稍后读、不感兴趣状态保存于数据库 |
| 处理队列 | 候选内容先持久化，再限量处理；剩余内容保留，临时失败可重试 |
| 运行反馈 | 展示来源最近轮次、成功检查、最近新增、过滤计数、积压和失败；首页每 30 秒刷新 |
| 通知与日报 | 提供控制台、Telegram、企业微信、Server 酱和钉钉通知器，按配置启用 |

前端适配桌面与手机，包含概览、资讯列表、详情、数据源、主题词和设置页面。

### 视频简介与 AI 摘要

B 站来源主要提供视频标题、简介、标签和部分热度数据，**当前没有自动获取或识别视频字幕**。页面中的“简介摘要”基于这些来源文字，不代表系统已经理解完整视频。

系统会跳过文字不足的摘要请求，并隐藏未通过质量检查的模型回复。没有摘要的内容仍可阅读来源简介、查看原始链接。

## 快速开始

### 环境

- **Python 3.12**：当前依赖锁文件和 CI 使用的版本，建议在虚拟环境中安装。
- **Node.js 24 + npm**：与当前 CI 保持一致。
- Python 的 `sqlite3` 需要支持 FTS5。
- 模型密钥、通知渠道和浏览器运行时均为按需配置项。

以下命令使用当前开发分支：

```bash
git clone --branch feat/health-panel-a https://github.com/chujieHong/ai-news-crawler.git
cd ai-news-crawler
```

### 1. 启动后端

在项目根目录打开终端：

```bash
cd crawler
python -m pip install -r requirements.lock
python -m uvicorn crawler.api.server:app --host 127.0.0.1 --port 8001
```

首次启动会初始化数据库和追加所需字段，并启动定时调度器。保持这个终端运行。

初次体验**不需要创建 `.env` 文件**。如果使用现有配置，请检查其中的密钥是否有效；`.env.example` 中的示例值只是占位符，不能直接使用。

### 2. 启动前端

另开终端，从项目根目录执行：

```bash
cd frontend
npm ci
npm run dev
```

打开 [http://localhost:5173](http://localhost:5173)。开发服务器把 `/api` 请求转发到 `http://127.0.0.1:8001`。

### 3. 设置你的信息流

1. 在“主题词”中调整关注方向，核对 `crawler/config/config.yaml` 中的关键词规则。
2. 在“数据源”中核对已有来源，或添加自己的来源。
3. 在概览中点击“立即抓取”，也可等待定时任务。
4. 在资讯列表中组合使用搜索、来源、主题和阅读视图。

仓库中的来源配置是起点，不保证上游接口始终可用。具体失败原因和处理进度可在首页查看。

> API 已内置调度器。不要同时运行多个 API worker、根目录的 `run_scheduler.py` 或另一个独立抓取进程。API 的数据目录锁防止多个 API 调度器共用目录，但不能替代对独立 CLI 进程的管理。

## 配置

### 配置位置与优先级

| 内容 | 默认位置 | 说明 |
| --- | --- | --- |
| 主配置 | `crawler/config/config.yaml` | 关键词规则、模型提供商、过滤阈值、单轮处理上限等 |
| 初始数据源 | `crawler/config/sources.yaml` | 没有运行时来源文件时使用 |
| 运行时数据源 | `crawler/data/sources.json` | 优先于 YAML；页面添加、删除来源及保存热度筛选时写入 |
| 运行时主题词 | `crawler/data/topics.json` | 存在时覆盖主配置中的主题词列表 |
| 运行时设置 | `crawler/data/settings.json` | 保存全局采集间隔 |
| 通知渠道 | `crawler/config/notifications.yaml` | 渠道开关和凭据引用；主配置中显式提供的渠道优先 |
| 本机环境变量 | `crawler/.env` | 模型及通知凭据等；系统环境变量优先 |

页面中的来源、主题词和全局间隔更改可在运行中生效。修改环境变量或主 YAML 配置后，应重启后端。

### 环境变量

按需在 `crawler/.env` 中填写。仅在本机试用且不启用模型时，可以使用下列空配置：

```dotenv
APP_ENV=development
API_TOKEN=
DEEPSEEK_API_KEY=
VOLCENGINE_API_KEY=
```

| 变量 | 用途 |
| --- | --- |
| `DEEPSEEK_API_KEY` | 启用 DeepSeek；具体模型和地址在主配置中设置 |
| `VOLCENGINE_API_KEY` | 启用豆包；需使用账号可访问的模型配置 |
| `API_TOKEN` | 服务访问令牌；生产环境必填 |
| `APP_ENV` | 设为 `production` 时启用生产访问要求 |
| `CORS_ORIGINS` | 允许跨域访问的来源，以逗号分隔；默认包含本地开发地址 |
| `CRAWLER_DATA_DIR` | 覆盖数据库与运行时数据目录，建议填写绝对路径 |
| `CRAWLER_START_PAUSED=1` | 启动调度器但暂停自动任务，适合检查配置或预览 |
| `CRAWLER_SKIP_DOTENV=1` | 跳过本机 `.env` 文件，适合隔离验证 |

不填写模型密钥时，仅使用规则筛选。填写 `API_TOKEN` 后，在前端“设置 → 访问令牌”中输入相同值；新输入的令牌只保留在当前浏览器会话中。

通知需同时核对渠道开关与实际凭据。请按 [通知配置](crawler/config/notifications.yaml) 中的变量名设置，勿直接使用 `.env.example` 中的占位符。

### 数据源类型

| 类型 | 适用内容 | 额外配置 |
| --- | --- | --- |
| `rss` | RSS / Atom 订阅 | 订阅 URL |
| `web` | 静态 HTML 页面 | 根据站点结构配置 CSS 选择器 |
| `api` | JSON 接口 | 查询参数、数据路径，按需配置详情和扩展接口 |
| `dynamic` | 需要 JavaScript 渲染的页面 | 开发环境需浏览器运行时；生产环境默认禁用 |

下面是 B 站 API 来源的配置示例，可参照加入 `sources.yaml` 的 `sources` 列表。运行时已有 `sources.json` 时，应修改实际生效的来源配置。

```yaml
- name: "b站_示例主题"
  type: api
  url: "https://api.bilibili.com/x/web-interface/search/type"
  schedule: "*/10 * * * *"
  category: "视频"
  enabled: true
  api_params:
    warmup_url: "https://www.bilibili.com/"
    query_params:
      search_type: video
      keyword: "示例主题"
      page_size: 30
    data_path: "data.result"
    related_api: "https://api.bilibili.com/x/web-interface/archive/related?aid={aid}"
    related_parents_max: 5
    related_articles_max: 20
    related_delay: 2.0
    tags_api: "https://api.bilibili.com/x/tag/archive/tags?aid={aid}"
    tags_max: 30
    tags_delay: 2.0
```

标签查询有每源每轮预算，相关推荐只扩展一层。热度筛选仅作用于接口返回的指标；例如搜索接口缺少投币数时，该指标无法用于筛除该条视频。

## 采集与处理流程

```text
定时任务 / 手动触发
        ↓
获取与解析来源内容
        ↓
URL 去重、关键词 / 主题规则、热度筛选
        ↓
按配置补充标签与相关推荐
        ↓
候选内容持久化为待处理记录
        ↓
按单轮上限执行相关性评分与摘要检查
        ↓
可阅读内容 / 相关性排除 / 失败待重试
        ↓
搜索、阅读管理，以及按配置推送
```

- **去重与首次收录时间**：恢复 URL 集合不依赖指纹是否存在；重复采集不改写首次收录时间。文本可使用 SimHash 近似去重，视频使用 URL 去重，避免相似简介造成误判。
- **限量处理**：`filter.max_articles_per_run` 控制单个来源每轮的处理数量，超出部分留在持久化队列中。
- **有限重试**：临时处理异常或摘要生成失败后，最早 5 分钟后在后续轮次重试，自动处理最多尝试 3 次。模型判定不相关与临时服务失败分别记录。
- **手动重新处理**：在“待处理与失败”视图或详情中检查内容。点击“重新处理”会重新排队，等待下一轮任务，并非立即完成。
- **轮次状态**：检查完成但没有新增也属于成功；部分处理异常记录为 `partial`，抓取或处理失败记录为 `failed`。进程重启时，上次未完成的任务会被标记为中断。

### 摘要状态

| 状态 | 含义与后续操作 |
| --- | --- |
| `ready` | 已通过当前摘要质量检查；仍需以原始来源为准 |
| `insufficient` | 来源文字不足，跳过生成 |
| `unavailable` | 未配置模型服务；配置后可手动重新处理 |
| `invalid` | 模型回复未通过质量检查，隐藏该摘要，可手动重新处理 |
| `failed` | 生成暂时失败，按重试规则处理；达到上限后需手动重新排队 |
| `pending` | 尚待处理；结合处理状态查看是否存在评分失败或重试积压 |

旧数据中未通过检查的摘要不会被直接删除，但不再作为有效摘要展示。质量检查是规则校验，不等同于事实核验。

## 页面与接口

| 页面 | 用途 |
| --- | --- |
| `/` | 搜索、最近收录、来源健康状态、刷新与采集控制 |
| `/articles` | 组合筛选；全部、未读、收藏、稍后读、不感兴趣及待处理视图 |
| `/articles/:id` | 来源内容、摘要状态、原文入口及阅读管理 |
| `/sources` | 来源列表与添加、删除 |
| `/sources/:name/settings` | B 站来源的热度区间筛选 |
| `/topics` | 主题词管理 |
| `/settings` | 访问令牌与全局采集间隔 |

后端启动后，可在 [交互式 API 文档](http://127.0.0.1:8001/docs) 中查看完整参数。主要接口如下：

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| `GET` | `/healthz` | 无需令牌的基础存活检查，不代表采集成功 |
| `GET` | `/api/v1/articles` | 分页列表与筛选 |
| `GET` | `/api/v1/articles/search` | 全文搜索，支持 `source`、`topic`、`view` 组合条件 |
| `GET` | `/api/v1/articles/{id}` | 内容详情 |
| `PUT` | `/api/v1/articles/{id}/preferences` | 更新已读、收藏、稍后读或不感兴趣状态 |
| `POST` | `/api/v1/articles/{id}/retry` | 重新加入处理队列 |
| `GET` | `/api/v1/stats`、`/api/v1/health` | 收录统计与采集健康信息 |
| `POST` | `/api/v1/crawl/run` | 后台启动一轮抓取 |
| `GET` / `POST` | `/api/v1/scheduler/status`、`/api/v1/scheduler/toggle` | 查询、暂停或恢复调度器 |

数据源、主题词、采集间隔及删除接口详见 API 文档。配置令牌后，业务接口使用 `Authorization: Bearer <API_TOKEN>` 鉴权。

## 命令行

以下命令在 `crawler/` 目录、已安装依赖的 Python 环境中执行。查询类命令应在数据库完成首次初始化后使用。

```bash
python -m crawler --help
python -m crawler list sources
python -m crawler search "AI Agent"
python -m crawler list articles --limit 20
python -m crawler metrics
python -m crawler digest
```

独立执行单个来源时，可使用 `python -m crawler crawl --source "36kr_ai"`；API 正在运行时，优先通过页面触发，避免启动独立抓取进程。

`digest` 默认只列出近期内容供预览；`digest --send` 才会构建并向已启用的通知渠道发送日报。

## 数据与备份

默认数据目录为 `crawler/data/`，可用 `CRAWLER_DATA_DIR` 覆盖。

```text
crawler/data/
├── crawler.db       # 内容、阅读偏好、日报关联与抓取轮次
├── sources.json     # 运行时来源
├── topics.json      # 运行时主题词
├── settings.json    # 全局采集间隔
├── scheduler.lock   # API 调度器进程锁
└── logs/            # 日志目录
```

升级时采用追加字段迁移，保留已有资讯；删除资讯会同步移除日报关联，保留日报记录本身。

升级前备份数据库和运行时 JSON 配置，模型及通知凭据另行妥善保存。最简单的备份方式是停止后端后复制数据目录；运行中备份请使用 SQLite backup 接口，不要只复制处于 WAL 模式的数据库主文件。

运行时数据、`.env`、日志及虚拟环境都不应提交到 Git；在仓库内创建虚拟环境时，请确认其目录已被忽略。

## 部署

提供面向 Ubuntu 的 nginx + systemd 部署脚本。先构建前端，再从项目根目录使用 Bash 打包；Windows 可使用 Git Bash：

```bash
cd frontend
npm ci
npm run build
cd ..
bash deploy/build_package.sh
```

生成 `deploy/deploy.tar.gz`。上传至服务器、解压并执行部署脚本的步骤见 [部署手册](deploy/README.md)。

部署脚本会安装锁定依赖、保留已有环境文件、覆盖代码前备份运行时数据，并注册 systemd 服务。首次安装会生成 API 令牌。

**生产访问要求：**

- 设置 `APP_ENV=production` 与非空 `API_TOKEN`。
- 配置域名、证书及 HTTPS。仓库提供的 nginx 模板只监听 HTTP，部署脚本不会自动完成 TLS 配置；公网明文 API 请求会被拒绝。
- 仅信任 nginx 所在 loopback 地址的代理头，后端绑定 `127.0.0.1`。将令牌填入前端设置页后访问业务接口。
- 使用单个 API worker，并按实际业务需求配置和检查通知渠道。

RSS、静态网页和 API 采集使用公网请求校验：只允许 HTTP/HTTPS 的 80/443 端口，校验跳转和 DNS 结果，并连接到已检查的 IP；响应内容上限为 10MB。受保护的 HTTP 采集不支持转发代理。

生产环境禁用未隔离的动态网页抓取。若需要动态浏览器或代理采集，应先设计独立、隔离的执行环境。

## 开发与验证

```bash
# 后端：从项目根目录执行
cd crawler
python -m unittest discover -s tests -v
```

```bash
# 前端：另开终端，从项目根目录执行
cd frontend
npm ci
npm run build
```

离线回归覆盖迁移、去重、积压保留、失败重试、关联删除、组合筛选、阅读状态、配置原子写入、调度器锁和网络访问限制。测试使用独立数据目录及内存数据库，不需要真实模型或通知凭据。

[GitHub Actions](https://github.com/chujieHong/ai-news-crawler/actions/workflows/ci.yml) 在 Windows / Linux 上执行后端回归测试与前端构建。CI 不验证第三方站点的实时可用性。

后端使用 `requirements.txt` 声明直接依赖，`requirements.lock` 锁定传递依赖。更新依赖后，从项目根目录重新生成锁文件并验证：

```bash
uv pip compile crawler/requirements.txt --universal --python-version 3.12 --output-file crawler/requirements.lock
```

前端使用 `package-lock.json`，日常安装优先使用 `npm ci`。

### 代码结构

```text
crawler/
├── crawler/
│   ├── api/                # REST API 与访问控制
│   ├── fetcher/            # 来源适配与网络访问校验
│   ├── parser/             # 内容解析
│   ├── filter/             # 规则、相关性与去重
│   ├── scheduler/          # 调度、处理队列与进程锁
│   ├── storage/            # 模型、SQLite 迁移与数据访问
│   ├── aggregator/         # 摘要与日报
│   ├── notifier/           # 通知渠道
│   ├── monitor/            # 轮次指标与错误分类
│   └── llm/                # 模型客户端与提示词
├── config/                 # YAML 配置
└── tests/                  # 离线回归测试
frontend/src/
├── views/                  # 页面
├── components/             # 阅读管理、状态提示与健康面板
├── api/                    # 接口封装
└── styles/                 # 页面样式
.github/workflows/          # CI
deploy/                     # 打包、nginx 与 systemd 配置
```

## 常见问题

**页面打不开，或能打开但没有内容？**

确认前后端进程均在运行。直接打开 HTML 文件、只启动前端或关闭开发终端，都不能提供完整服务。先检查 `http://127.0.0.1:8001/healthz`，再查看页面错误提示、后端日志和首页健康信息。

**返回 401 / 403？**

核对服务端 `API_TOKEN` 与前端设置；复制 `.env.example` 后若保留了示例令牌，也会启用鉴权。开发环境不配置令牌时，只允许本机回环访问。

**生产环境返回 426？**

检查是否通过 HTTPS 访问，以及 nginx 是否正确传递来源和协议。HTTP 页面能打开，不代表业务 API 已满足生产访问要求。

**没有新内容，是否说明采集失败？**

不一定。内容可能已重复、被规则过滤或未达到相关性阈值。先看轮次状态与过滤计数，而不是只看新增数量。

**为什么 B 站请求被限制或出现 `-412`？**

这通常是上游平台的访问限制。减少来源或扩展量、增加间隔，并遵守来源站点的访问规则；系统的限流配置不能保证请求一定成功。

## 已知限制

- 当前面向个人自托管。访问令牌是服务级控制，阅读偏好不按用户隔离。
- 调度器与 API 共用进程，没有分布式任务队列或多 worker 扩展能力。
- 视频没有字幕提取或语音识别；采集到的内容与热度字段受上游接口限制。
- AI 评分、摘要规则和关键词筛选都可能误判，需要结合原始来源判断。
- 目前没有语义推荐、内容导出或完整的趋势图表；健康面板主要用于检查执行结果。

## 许可证

[MIT](LICENSE)