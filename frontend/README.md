# Crawler 前端

Vue 3 + Vue Router + Vite，调用现有 FastAPI `/api/v1` 接口。

## 本地开发

```powershell
cd D:\develop\ai\frontend
npm install
npm run dev
```

前端默认运行于 `http://localhost:5173`，开发代理指向 `http://127.0.0.1:8001`。后端启动方式见项目根目录 README。

```powershell
npm run build
npm run preview
```

生产文件输出到 `dist/`；生产环境通过 nginx 将 `/api/` 转发至后端。

## 视觉与组件

参考 Apple 官网的留白、字号层级、中性色和蓝色操作按钮，保留 Crawler 自身品牌与资讯工具的使用方式。

- `src/style.css`：设计变量、全站导航、基础控件、可访问性与响应式规则。
- `src/styles/pages.css`：首页、资讯列表、阅读页及管理页面布局。
- `src/components/`：统一图标、资讯卡片及加载／空白／错误状态。
- `src/utils/format.js`：日期、数字和错误信息格式化。

页面支持桌面和手机宽度、键盘焦点、移动导航及减少动态效果的系统偏好；不依赖外部字体、图片服务或 UI 框架。

全文搜索支持同时按来源、主题、收藏／未读／稍后读／不感兴趣筛选。阅读偏好保存在后端数据库；打开详情会标记已读，也可手动改回未读。首页每 30 秒刷新统计与抓取健康状态。

## 访问与内容状态

需要鉴权时在设置页填写 API 令牌；新令牌只保留于当前浏览器会话。视频内容明确标记为简介，未获取字幕时不会宣称理解整个视频。摘要不足、模型拒绝或服务失败分别展示状态；手动“重新处理”加入持久化队列，在下次抓取轮次执行。
