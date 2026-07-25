"""完整抓取流水线编排 — 抓取→解析→过滤→摘要→存储→通知。"""

import logging
import time
from datetime import datetime
from typing import Optional

from crawler.config import Config, load_sources
from crawler.fetcher.api_fetcher import ApiFetcher
from crawler.fetcher.dynamic_fetcher import DynamicFetcher
from crawler.fetcher.proxy import ProxyManager
from crawler.fetcher.rss_fetcher import RssFetcher
from crawler.fetcher.web_fetcher import WebFetcher
from crawler.filter.deduplicator import Deduplicator
from crawler.filter.keyword_filter import KeywordFilter
from crawler.filter.llm_filter import LLMFilter
from crawler.llm.client import LLMClient
from crawler.aggregator.summarizer import Summarizer
from crawler.aggregator.digest_builder import DigestBuilder
from crawler.aggregator.ranker import Ranker
from crawler.monitor.metrics import MetricsCollector
from crawler.notifier.console_notifier import ConsoleNotifier
from crawler.notifier.dingtalk_notifier import DingTalkNotifier
from crawler.notifier.telegram_notifier import TelegramNotifier
from crawler.notifier.wechat_notifier import WeComNotifier, ServerChanNotifier
from crawler.parser.html_parser import HtmlParser
from crawler.parser.readability_parser import ReadabilityParser
from crawler.parser.rss_parser import RssParser
from crawler.storage.database import initialize_db
from crawler.storage.models import CrawlSource, SourceType
from crawler.storage.repository import ArticleRepository, DigestRepository

logger = logging.getLogger(__name__)


class CrawlPipeline:
    """完整的抓取→解析→过滤→摘要→存储→通知流水线。"""

    def __init__(self, config: Optional[Config] = None):
        self.config = config or Config.load()
        self._init_components()

    def _init_components(self):
        """初始化各组件。"""
        # 存储
        initialize_db()
        self.article_repo = ArticleRepository()
        self.digest_repo = DigestRepository()

        # 代理池
        c = self.config.crawler
        self.proxy_manager: Optional[ProxyManager] = None
        if c.proxy.enabled:
            proxy_dict = c.proxy.model_dump()
            # Pydantic 字段 proxy_list，兼容 YAML 的 list 键
            self.proxy_manager = ProxyManager.from_config(proxy_dict)
            if self.proxy_manager.total_count > 0:
                logger.info(f"代理池已加载: {self.proxy_manager.total_count} 个代理")
            else:
                logger.warning("代理池配置为启用但未找到代理，将使用直连")
                self.proxy_manager = None

        # 监控指标
        mc = self.config.monitor
        self.metrics = MetricsCollector(
            file_path=str(mc.metrics_file) if mc.metrics_file else "./data/metrics.json",
            retention_hours=mc.retention_hours,
        ) if mc.enabled else None

        # 抓取器
        self.fetchers = {
            SourceType.RSS: RssFetcher(
                timeout=c.timeout, proxy_manager=self.proxy_manager,
            ),
            SourceType.WEB: WebFetcher(
                timeout=c.timeout, max_retries=c.max_retries,
                request_delay=c.request_delay, proxy_manager=self.proxy_manager,
            ),
            SourceType.DYNAMIC: DynamicFetcher(
                timeout=c.timeout * 1000, proxy_manager=self.proxy_manager,
                browser_proxy=c.proxy.browser_proxy if c.proxy.enabled else "",
            ),
            SourceType.API: ApiFetcher(
                timeout=c.timeout, proxy_manager=self.proxy_manager,
            ),
        }

        # 解析器
        self.parsers = {
            SourceType.RSS: RssParser(),
            SourceType.WEB: ReadabilityParser(),
            SourceType.DYNAMIC: HtmlParser(),
            SourceType.API: ReadabilityParser(),
        }

        # 去重器
        self.dedup = Deduplicator(method=self.config.filter.dedup_method)
        urls, fps = self.article_repo.get_all_urls_and_fingerprints()
        self.dedup.load_existing(urls, fps)

        # 关键词过滤
        self.keyword_filter = KeywordFilter(
            include_patterns=self.config.interests.keywords_include,
            exclude_patterns=self.config.interests.keywords_exclude,
        )

        # LLM 客户端 — 显式构建配置字典
        llm_cfg = {
            "provider_order": self.config.llm.provider_order,
            "deepseek": self.config.llm.deepseek.model_dump(),
            "volcengine": self.config.llm.volcengine.model_dump(),
            "timeout": self.config.llm.deepseek.timeout,
        }
        self.llm = LLMClient(llm_cfg)

        # LLM 评分
        self.llm_filter = LLMFilter(
            interests=self.config.interests.topics,
            llm_client=self.llm,
            threshold=self.config.filter.relevance_threshold,
        )

        # 摘要器
        self.summarizer = Summarizer(llm_client=self.llm)

        # 排序器
        self.source_weights = {}
        for s in load_sources():
            self.source_weights[s["name"]] = s.get("weight", 1)
        self.ranker = Ranker()

        # 通知器列表
        self.notifiers = []
        self._init_notifiers()

    def _init_notifiers(self):
        """初始化启用的通知渠道。"""
        notif_config = self.config.notifications
        for channel in notif_config.channels:
            if not channel.enabled:
                continue
            try:
                if channel.type == "console":
                    self.notifiers.append(ConsoleNotifier())
                elif channel.type == "telegram" and hasattr(channel, 'bot_token'):
                    self.notifiers.append(TelegramNotifier(channel.bot_token, channel.chat_id))
                elif channel.type == "wechat_work" and hasattr(channel, 'webhook_url'):
                    self.notifiers.append(WeComNotifier(channel.webhook_url))
                elif channel.type == "serverchan" and hasattr(channel, 'send_key'):
                    self.notifiers.append(ServerChanNotifier(channel.send_key))
                elif channel.type == "dingtalk" and hasattr(channel, 'webhook_url'):
                    self.notifiers.append(DingTalkNotifier(channel.webhook_url,
                                                          getattr(channel, 'secret', '')))
            except Exception as e:
                logger.warning(f"通知器初始化失败 ({channel.name}): {e}")

    def run_source(self, source: CrawlSource) -> int:
        """对单个数据源执行完整流水线。"""
        logger.info(f"开始处理: {source.name} ({source.url})")

        start_time = time.time()
        articles_count = 0

        # 1. 抓取
        fetcher = self.fetchers.get(source.type)
        if not fetcher:
            logger.warning(f"不支持的源类型: {source.type}")
            self._record_metrics(source.name, False, 0, error="不支持的源类型")
            return 0

        try:
            raw_articles = fetcher.fetch(source)
        except Exception as e:
            logger.error(f"抓取失败 {source.name}: {e}")
            self._record_metrics(source.name, False, _elapsed_ms(start_time), error=str(e))
            logger.debug(f"抓取失败 {source.name} 详细: ", exc_info=True)
            return 0

        if not raw_articles:
            logger.info(f"{source.name}: 无新内容")
            self._record_metrics(source.name, True, _elapsed_ms(start_time))
            return 0

        # 2. 解析
        parser = self.parsers.get(source.type, HtmlParser())
        if source.type == SourceType.WEB or source.type == SourceType.DYNAMIC:
            parsed = []
            for raw in raw_articles:
                if raw.content_html:
                    # 列表页（有 article 选择器）→ 多篇提取
                    # 单页（无 article 选择器）→ 单篇提取
                    hp = HtmlParser(source.selectors or {})
                    if source.selectors and source.selectors.get("article"):
                        articles = hp.parse_list(raw.content_html, raw.url)
                    else:
                        articles = [hp.parse(raw.content_html, raw.url)]

                    for article in articles:
                        article.source = source.name
                        article.category = source.category
                        parsed.append(article)
                else:
                    parsed.append(raw)
        else:
            parsed = raw_articles

        # 3. 去重 + 关键词过滤
        new_articles = []
        for article in parsed:
            if self.dedup.is_duplicate(article):
                continue
            if not self.keyword_filter.is_relevant(article):
                continue
            self.dedup.mark_seen(article)
            new_articles.append(article)

        if not new_articles:
            logger.info(f"{source.name}: 过滤后无新增")
            return 0

        # 4. LLM 评分 + 摘要
        processed = []
        for article in new_articles[:self.config.filter.max_articles_per_run]:
            # 相关度评分
            try:
                if self.llm.is_available():
                    article.relevance_score = self.llm_filter.score(article)
                    if article.relevance_score < self.config.filter.relevance_threshold:
                        continue
            except Exception as e:
                logger.warning(f"LLM 评分失败: {e}")
                article.relevance_score = 0.6

            # 生成摘要
            try:
                article.summary = self.summarizer.summarize(article)
            except Exception as e:
                logger.warning(f"摘要生成失败: {e}")

            processed.append(article)

        # 4.5. 综合排序
        if processed and self.source_weights:
            processed = self.ranker.rank(processed, self.source_weights)

        # 5. 存入数据库
        saved_ids = []
        for article in processed:
            try:
                article_id = self.article_repo.save(article)
                saved_ids.append(article_id)
                # 更新摘要和评分
                if article.summary:
                    self.article_repo.update_summary(
                        article_id, article.summary, article.keywords,
                        article.relevance_score or 0.5
                    )
            except Exception as e:
                logger.error(f"存储失败: {e}")

        logger.info(f"{source.name}: 完成 {len(saved_ids)}/{len(processed)} 篇")
        articles_count = len(saved_ids)
        self._record_metrics(source.name, True, _elapsed_ms(start_time), articles_count)
        return articles_count

    def run_all(self, source_list: Optional[list[CrawlSource]] = None) -> int:
        """执行所有启用的数据源。"""
        if source_list is None:
            sources_data = load_sources()
            source_list = [CrawlSource(**s) for s in sources_data if s.get("enabled", True)]

        total = 0
        for source in source_list:
            if not source.enabled:
                continue
            count = self.run_source(source)
            total += count

        return total

    def build_and_send_digest(self, hours: int = 24):
        """构建日报并发送到所有启用的通知器。"""
        articles = self.article_repo.get_recent(hours=hours)
        if not articles:
            logger.info("无文章，跳过日报")
            return

        builder = DigestBuilder(llm_client=self.llm)
        digest = builder.build(articles, period_hours=hours)

        # 保存到数据库
        article_ids = [a.id for a in digest.articles if a.id]
        self.digest_repo.save(digest, article_ids)

        # 发送
        for notifier in self.notifiers:
            try:
                notifier.send_digest(digest)
            except Exception as e:
                logger.error(f"日报发送失败 ({notifier.get_name()}): {e}")

    # ------------------------------------------------------------------
    # 内部方法
    # ------------------------------------------------------------------

    def close(self):
        """释放所有资源（HTTP 连接池、数据库连接等）。"""
        for fetcher in self.fetchers.values():
            try:
                fetcher.close()
            except Exception:
                pass
        try:
            self.article_repo.close()
        except Exception:
            pass
        try:
            self.digest_repo.close()
        except Exception:
            pass

    def _record_metrics(self, source: str, success: bool, latency_ms: float,
                        articles_count: int = 0, error: str = ""):
        """记录抓取指标。"""
        if self.metrics:
            self.metrics.record_request(
                source=source, success=success, latency_ms=latency_ms,
                articles_count=articles_count, error=error,
            )


def _elapsed_ms(start_time: float) -> float:
    """计算从 start_time 到现在的毫秒数。"""
    return (time.time() - start_time) * 1000
