"""项目常量与默认配置路径。"""

from pathlib import Path

# 项目根目录 (假设是 crawler/ 的父目录)
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# 加载 .env（python-dotenv）。不覆盖已存在的系统环境变量（优先级：系统 > .env）。
# 此前 .env 从未被读取，导致 DEEPSEEK_API_KEY / WECOM_WEBHOOK_URL 等全部失效。
from dotenv import load_dotenv

_DOTENV_PATHS = [PROJECT_ROOT / ".env", Path.cwd() / ".env"]
for _p in _DOTENV_PATHS:
    if _p.is_file():
        load_dotenv(_p, override=False)
        break

# 配置目录
CONFIG_DIR = PROJECT_ROOT / "config"

# 默认配置文件路径
CONFIG_FILE = CONFIG_DIR / "config.yaml"
SOURCES_FILE = CONFIG_DIR / "sources.yaml"
NOTIFICATIONS_FILE = CONFIG_DIR / "notifications.yaml"

# 数据目录
DATA_DIR = PROJECT_ROOT / "data"
DATABASE_PATH = DATA_DIR / "crawler.db"  # 保留兼容旧路径引用

# MySQL 连接配置（从环境变量 / .env 读取）
import os
MYSQL_CONFIG = {
    "host": os.getenv("MYSQL_HOST", "127.0.0.1"),
    "port": int(os.getenv("MYSQL_PORT", "3306")),
    "user": os.getenv("MYSQL_USER", "root"),
    "password": os.getenv("MYSQL_PASSWORD", "123456"),
    "database": os.getenv("MYSQL_DATABASE", "ai_news"),
    "charset": "utf8mb4",
}
STATE_FILE = DATA_DIR / "state.json"
TOPICS_FILE = DATA_DIR / "topics.json"
SOURCES_RUNTIME_FILE = DATA_DIR / "sources.json"
SETTINGS_FILE = DATA_DIR / "settings.json"
LOG_DIR = DATA_DIR / "logs"

# 确保数据目录存在
DATA_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)

# 来源类型枚举
SOURCE_TYPES = {
    "rss": "RSS/Atom 订阅源",
    "web": "静态网页",
    "dynamic": "动态网页 (需渲染 JS)",
    "api": "JSON API 接口",
}

# 文章状态（规范定义在 models.py，此处保留向后兼容）
# 新代码请使用: from crawler.storage.models import ArticleStatus
class ArticleStatus:
    NEW = "new"
    SUMMARIZED = "summarized"
    SENT = "sent"
    FAILED = "failed"

# ---------------------------------------------------------------------------
# 内容处理默认截断值（可被 config.yaml 覆盖）
# ---------------------------------------------------------------------------
DEFAULT_TRUNCATION = {
    "content_for_scoring": 800,     # LLM 评分时截取的文章长度
    "content_for_summary": 3000,    # LLM 摘要时截取的文章长度
    "content_for_keypoints": 3000,  # 关键点提取时截取的长度
    "rss_content_max": 10000,       # RSS 内容最大保留长度
    "digest_article_preview": 100,  # 日报中每篇文章预览长度
}

# 默认 User-Agent
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/125.0.0.0 Safari/537.36"
)

# LLM 配置默认值
DEFAULT_LLM_CONFIG = {
    "max_tokens": 2048,
    "temperature": 0.3,
    "timeout": 60,
}

# 默认兴趣主题
DEFAULT_INTERESTS = {
    "topics": [
        "大模型技术进展",
        "AI Agent 开发",
        "AI 编程工具",
        "AI 行业投融资",
        "AI 芯片与算力",
        "开源 AI 项目",
    ],
}
