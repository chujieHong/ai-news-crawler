# AI News 爬虫 — 云服务器部署手册

把你本地的爬虫系统部署到腾讯云服务器（Ubuntu 24.04），全程约 15~30 分钟。

---

## 一、部署前：在本地电脑打包

### 1.1 构建前端（如果 dist 不是最新）

```bash
cd frontend
npm run build
```

### 1.2 打包部署包

在项目根目录用 **Git Bash** 运行：

```bash
bash deploy/build_package.sh
```

生成产物：`deploy/deploy.tar.gz`（约 3~5 MB）。

---

## 二、连接你的服务器

### 2.1 获取登录信息

1. 打开 **腾讯云控制台** → **轻量应用服务器** → 你的服务器
2. 记下 **公网 IP**（形如 `1.2.3.4`）
3. 确认 **登录密码**（创建时选的密码；忘了就在控制台"重置密码"）

### 2.2 连接（二选一）

**方式 A — 网页终端（最简单，不需要装任何东西）**
控制台服务器详情页 → 点击 **「登录」**（OrcaTerm 网页终端）→ 输入用户名 `root` + 密码。

**方式 B — 本机 SSH**
Windows 打开 PowerShell，输入：

```powershell
ssh root@你的公网IP
```

输入密码即可（密码不显示是正常的）。

---

## 三、上传部署包到服务器

在**本机**打开 PowerShell（不是你服务器的终端），运行：

```powershell
scp d:\develop\ai\deploy\deploy.tar.gz root@你的公网IP:/root/
```

> 会提示输入服务器密码。`d:\develop\ai` 换成你的项目实际路径。

---

## 四、在服务器上解压 + 一键部署

回到服务器终端（网页终端或 SSH），运行：

```bash
cd /root
mkdir -p ainews && tar -xzf deploy.tar.gz -C ainews
cd ainews
sudo bash deploy.sh
```

脚本会自动完成：
- 安装 nginx + Python 环境
- 复制代码到 `/opt/ainews/`
- 安装 Python 依赖（几分钟，耐心等）
- 配置 nginx 反代
- 注册 systemd 服务（开机自启 + 崩了自动重启）
- 健康检查

看到 **`🎉 部署成功`** 就说明搞定了。

---

## 五、必做：填 API Key

编辑环境变量文件：

```bash
nano /opt/ainews/ainews.env
```

把你本地 `crawler/.env` 里的 **`DEEPSEEK_API_KEY`** 值复制进去（保留自动生成的 `API_TOKEN`），然后保存退出（`Ctrl+O` → 回车 → `Ctrl+X`），重启服务：

```bash
systemctl restart ainews
```

---

## 六、验证

在浏览器打开：

```
http://你的公网IP
```

看到前端页面 + 文章列表 = 部署成功。

常用命令：

```bash
systemctl status ainews        # 看服务状态
journalctl -u ainews -f        # 实时看爬虫日志
curl http://127.0.0.1:8001/api/v1/stats   # 后端自检
```

---

## 七、绑定域名（备案通过后）

1. 在域名商（腾讯云/阿里云）控制台添加解析记录：`A` 记录 → 主机记录 `@` → 记录值填服务器公网 IP
2. 修改 nginx 配置文件 `/etc/nginx/sites-available/ainews.conf` 里的 `server_name _;` 为你的域名，并 `systemctl reload nginx`
3. 用 `http://你的域名` 访问

---

## 常见问题

| 现象 | 处理 |
|---|---|
| 部署后页面打不开 | `systemctl status ainews` 看服务是否 running；`journalctl -u ainews -e` 看报错 |
| 页面能开但列表空 | 首次要等爬虫跑一轮，或点页面上的"立即抓取" |
| 爬虫抓不到 B站（-412） | 服务器 IP 是机房 IP，B站风控更严。把 `data/sources.json` 里 `related_delay`/`tags_delay` 调大，或加 `request_delay` |
| 想加登录密码保护 | 见下方「可选：nginx 登录密码」 |

## 可选：额外添加 nginx Basic Auth

一行命令生成密码文件（密码设为你的，例如 `hr123456`）：

```bash
apt-get install -y apache2-utils
htpasswd -c /etc/nginx/htpasswd ainews   # 会提示输入密码
```

然后在 `/etc/nginx/sites-available/ainews.conf` 的 `server {` 里加两行：

```nginx
    auth_basic "Restricted";
    auth_basic_user_file /etc/nginx/htpasswd;
```

最后 `systemctl reload nginx`。之后访问站点需输入你设置的账号密码。


## 当前生产要求

部署前配置域名与 HTTPS。`APP_ENV=production` 不允许空 API_TOKEN，也不接受公网明文 API 请求。首次安装自动生成随机 API_TOKEN，已有环境文件不会被覆盖。在服务器环境文件中读取令牌后，填入前端“设置 → 访问令牌”。LLM Key 为可选项。

部署会先停止服务并备份现有 data 目录，再覆盖代码；不会删除历史数据库。依赖使用 requirements.lock。`/healthz` 仅返回进程存活状态，可用于不携带凭据的基础检查；业务统计与健康面板仍要求鉴权。

转发代理抓取及未隔离的生产动态抓取已禁用。新增内部数据源应通过独立隔离执行环境实现。
