"""完整抓取流水线编排 — 抓取→解析→过滤→摘要→存储→通知。"""

import logging
import re
import time
import threading
from collections import defaultdict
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
from crawler.monitor.error_classifier import classify
from crawler.monitor.metrics import MetricsCollector
from crawler.notifier.console_notifier import ConsoleNotifier
from crawler.notifier.dingtalk_notifier import DingTalkNotifier
from crawler.notifier.telegram_notifier import TelegramNotifier
from crawler.notifier.wechat_notifier import WeComNotifier, ServerChanNotifier
from crawler.parser.html_parser import HtmlParser
from crawler.storage.database import initialize_db
from crawler.storage.models import Article, CrawlSource, ErrorCode, SourceType
from crawler.storage.repository import (
    ArticleRepository,
    CrawlRunsRepository,
    DigestRepository,
)

logger = logging.getLogger(__name__)


class _TagBudget:
    """B站标签接口调用预算（每源每轮 30 次，防风控）。

    先扣费再调用：调用失败也占用预算（风控成本按次计）。
    标题已命中主题词的视频不消耗预算（快速通道）。
    """

    def __init__(self, limit: int):
        self.limit = max(int(limit), 0)
        self.used = 0

    def acquire(self) -> bool:
        """尝试获取一次预算，预算耗尽返回 False。"""
        if self.used >= self.limit:
            return False
        self.used += 1
        return True


# B站 av 链接的 aid 提取（av 后跟数字，如 http://www.bilibili.com/video/av116976303211906）
_AID_RE = re.compile(r"av(\d+)")


def _extract_aid(url: str) -> Optional[str]:
    """从 B站 av 链接中提取 AVID。

    B站搜索 API 返回的 arcurl 是 av 格式（http://www.bilibili.com/video/av{aid}），
    相关推荐接口支持 aid 参数。b23.tv 短链 / cheese 付费课程链接不含 av 数字，
    返回 None（这些视频不做相关推荐扩展）。
    """
    m = _AID_RE.search(url or "")
    return m.group(1) if m else None


class CrawlPipeline:
    """完整的抓取→解析→过滤→摘要→存储→通知流水线。"""

    def __init__(self, config: Optional[Config] = None):
        self.config = config or Config.load()
        self._source_locks = defaultdict(threading.Lock)
        self._context = threading.local()
        self._init_components()

    def _init_components(self):
        """初始化各组件。"""
        # 存储
        initialize_db()
        self.article_repo = ArticleRepository()
        self.digest_repo = DigestRepository()
        self.runs_repo = CrawlRunsRepository()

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
        self.metrics = (
            MetricsCollector(
                file_path=(
                    str(mc.metrics_file) if mc.metrics_file else "./data/metrics.json"
                ),
                retention_hours=mc.retention_hours,
            )
            if mc.enabled
            else None
        )

        # 抓取器
        self.fetchers = {
            SourceType.RSS: RssFetcher(
                timeout=c.timeout,
                proxy_manager=self.proxy_manager,
            ),
            SourceType.WEB: WebFetcher(
                timeout=c.timeout,
                max_retries=c.max_retries,
                user_agent=c.user_agent,
                request_delay=c.request_delay,
                proxy_manager=self.proxy_manager,
            ),
            SourceType.DYNAMIC: DynamicFetcher(
                timeout=c.timeout * 1000,
                proxy_manager=self.proxy_manager,
                browser_proxy=c.proxy.browser_proxy if c.proxy.enabled else "",
            ),
            SourceType.API: ApiFetcher(
                timeout=c.timeout,
                proxy_manager=self.proxy_manager,
                user_agent=c.user_agent,
            ),
        }

        # 去重器
        self.dedup = Deduplicator(method=self.config.filter.dedup_method)
        urls, fps = self.article_repo.get_all_urls_and_fingerprints()
        self.dedup.load_existing(urls, fps)

        # 关键词过滤（静态模式 + 当前主题词派生模式）
        self.keyword_filter = KeywordFilter(
            include_patterns=self.config.interests.keywords_include,
            exclude_patterns=self.config.interests.keywords_exclude,
        )
        # 将当前主题词也注入关键词过滤器
        topics = self.config.interests.topics
        if topics:
            self.keyword_filter.update_patterns(topics=topics)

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
                elif channel.type == "telegram" and hasattr(channel, "bot_token"):
                    self.notifiers.append(
                        TelegramNotifier(channel.bot_token, channel.chat_id)
                    )
                elif channel.type == "wechat_work" and hasattr(channel, "webhook_url"):
                    self.notifiers.append(WeComNotifier(channel.webhook_url))
                elif channel.type == "serverchan" and hasattr(channel, "send_key"):
                    self.notifiers.append(ServerChanNotifier(channel.send_key))
                elif channel.type == "dingtalk" and hasattr(channel, "webhook_url"):
                    self.notifiers.append(
                        DingTalkNotifier(
                            channel.webhook_url, getattr(channel, "secret", "")
                        )
                    )
            except Exception as e:
                logger.warning(f"通知器初始化失败 ({channel.name}): {e}")

    def update_interests(self, topics: list[str]) -> None:
        """运行时更新兴趣主题：同步更新关键词过滤器和 LLM 过滤器。

        当用户通过 API 增删主题词时调用，确保关键词预筛和 LLM
        语义过滤使用同一套主题词，避免出现「关键词放行但 LLM 意图拦截」
        或「关键词误拦但 LLM 本可通过」的错位。
        """
        self.llm_filter.update_interests(topics)
        self.keyword_filter.update_patterns(topics=topics)

    def run_source(self, source: CrawlSource, trigger: str = "scheduled") -> int:
        # Shared by scheduled and manual runs; protects one source from overlapping work.
        lock = self._source_locks[source.name]
        if not lock.acquire(blocking=False):
            logger.info("%s 已在抓取，跳过重复触发", source.name)
            return 0
        started = time.monotonic()
        run_id = None
        self._context.warnings = []
        counts = dict(
            articles_fetched=0,
            articles_filtered=0,
            articles_rejected=0,
            articles_pending=0,
            summary_failed=0,
        )
        saved = []
        duplicate_count = 0
        errors = []
        try:
            run_id = self.runs_repo.start_run(source.name, trigger=trigger)
            fetcher = self.fetchers.get(source.type)
            if fetcher is None:
                raise ValueError(f"不支持的源类型: {source.type}")
            try:
                raw = fetcher.fetch(source)
            except Exception as exc:
                raw = []
                errors.append(exc)
            parsed = []
            for item in raw:
                if (
                    source.type in (SourceType.WEB, SourceType.DYNAMIC)
                    and item.content_html
                ):
                    parser = HtmlParser(source.selectors or {})
                    extracted = (
                        parser.parse_list(item.content_html, item.url)
                        if (source.selectors or {}).get("article")
                        else [parser.parse(item.content_html, item.url)]
                    )
                    for article in extracted:
                        article.source = source.name
                        article.category = source.category
                    parsed.extend(extracted)
                else:
                    parsed.append(item)
            counts["articles_fetched"] = len(parsed)
            budget = self._make_tag_budget(source)
            candidates = []
            urls = set()
            for article in parsed:
                if (
                    not article.url
                    or article.url in urls
                    or self.article_repo.get_by_url(article.url)
                ):
                    duplicate_count += 1
                    continue
                urls.add(article.url)
                if self.dedup.is_duplicate(article):
                    duplicate_count += 1
                    continue
                if not self._is_acceptable(
                    source, fetcher, budget, article
                ) or not self._filter_by_stats(source, article):
                    counts["articles_filtered"] += 1
                    continue
                candidates.append(article)
            candidates = self._expand_related(source, fetcher, candidates, budget)
            # Persist ALL candidates. The processing cap never discards the remainder.
            for article in candidates:
                try:
                    article.processing_state = "pending"
                    self.article_repo.save(article)
                except Exception as exc:
                    errors.append(exc)
            for article in self.article_repo.get_retryable(
                source.name, self.config.filter.max_articles_per_run
            ):
                was_accepted = article.processing_state == "accepted"
                try:
                    if self.llm.is_available():
                        article.relevance_score = self.llm_filter.score(article)
                        if (
                            article.relevance_score
                            < self.config.filter.relevance_threshold
                        ):
                            self.article_repo.finish_processing(article, rejected=True)
                            counts["articles_rejected"] += 1
                            continue
                    article.summary = self.summarizer.summarize(article)
                    self.article_repo.finish_processing(article)
                    if article.summary_status in ("failed", "invalid"):
                        counts["summary_failed"] += 1
                    self.dedup.mark_seen(article)
                    if not was_accepted:
                        saved.append(article)
                except Exception as exc:
                    errors.append(exc)
                    self.article_repo.finish_processing(article, error=str(exc))
            counts["articles_pending"] = self.article_repo.conn.execute(
                "SELECT COUNT(*) FROM articles WHERE source=? AND processing_state IN ('pending','failed')",
                (source.name,),
            ).fetchone()[0]
            errors.extend(self._context.warnings)
            duration = int((time.monotonic() - started) * 1000)
            if errors and not saved:
                self.runs_repo.finish_failed(
                    run_id, classify(errors[0]), str(errors[0]), duration, source.name
                )
            else:
                self.runs_repo.finish_success(
                    run_id, len(saved), duplicate_count, duration
                )
                if errors or counts["summary_failed"]:
                    self.runs_repo.conn.execute(
                        "UPDATE crawl_runs SET status='partial',error_code=?,error_message=? WHERE id=?",
                        (
                            classify(errors[0]) if errors else ErrorCode.LLM,
                            (
                                str(errors[0])[:500]
                                if errors
                                else "部分摘要未通过检查或生成失败"
                            ),
                            run_id,
                        ),
                    )
            self.runs_repo.conn.execute(
                "UPDATE crawl_runs SET articles_fetched=?,articles_filtered=?,articles_rejected=?,articles_pending=?,summary_failed=? WHERE id=?",
                (*counts.values(), run_id),
            )
            self.runs_repo.conn.commit()
            if self.config.notifications.default_mode == "realtime":
                self._push_realtime(saved)
            return len(saved)
        except Exception as exc:
            logger.exception("处理 %s 失败", source.name)
            if run_id is not None:
                self.runs_repo.finish_failed(
                    run_id,
                    classify(exc),
                    str(exc),
                    int((time.monotonic() - started) * 1000),
                    source.name,
                )
            return 0
        finally:
            lock.release()
            from crawler.storage.database import close_connection

            close_connection()

    def _push_realtime(self, articles: list[Article]) -> None:
        """实时模式：对已入库文章逐篇推送（digest 模式不调用）。

        此前 send_article 在 5 个通知器里都实现了但全项目零调用，
        default_mode 切到 realtime 也无任何行为变化。此处补上真实推送路径。
        """
        for article in articles:
            if not article.id:
                continue
            for notifier in self.notifiers:
                try:
                    notifier.send_article(article)
                except Exception as e:
                    logger.warning(f"实时推送失败 ({notifier.get_name()}): {e}")

    def _expand_related(
        self,
        source: CrawlSource,
        fetcher,
        new_articles: list[Article],
        budget: Optional[_TagBudget] = None,
    ) -> list[Article]:
        """对命中主题词的视频扩展"相关推荐"（B站 archive/related 接口）。

        深度固定 1 层：只对列表页命中的父视频扩展一次，追加的相关文章
        不参与再次扩展。扩展出的文章按标题或标签匹配主题词。

        Args:
            source: 当前数据源
            fetcher: 已初始化的抓取器
            new_articles: 通过去重 + 关键词过滤的列表页命中视频（父视频）
            budget: 标签接口预算（与列表页共享，标题未命中时回退标签兜底）

        Returns:
            new_articles + 扩展命中视频（新增可能为 0）
        """
        params = source.api_params or {}
        # 启用条件：API 源 + 配置了 related_api + 抓取器是 ApiFetcher
        if (
            source.type != SourceType.API
            or not params.get("related_api")
            or not isinstance(fetcher, ApiFetcher)
        ):
            return new_articles

        try:
            related_max = int(params.get("related_max", 20))
            parents_max = int(params.get("related_parents_max", 5))
            articles_max = int(params.get("related_articles_max", 20))
            delay = float(
                params.get("related_delay", self.config.crawler.request_delay)
            )
        except (TypeError, ValueError):
            logger.warning(f"{source.name}: related_* 配置值非法，跳过扩展")
            return new_articles

        # 快照：只对列表页命中视频扩展 → 天然 1 层，追加的不再递归
        parents = list(new_articles[:parents_max])
        if not parents:
            return new_articles

        added: list[Article] = []
        seen_aids: set[str] = set()  # 单次运行内防多父视频重复推荐

        for parent in parents:
            aid = _extract_aid(parent.url)
            if not aid:
                # b23.tv 短链 / cheese 付费课程不含 av 数字，跳过该父视频
                logger.debug(f"{source.name}: 父视频无 aid，跳过扩展: {parent.url}")
                continue

            time.sleep(delay)  # 限流：每次相关请求前等待

            try:
                related = fetcher.fetch_related(source, aid)
            except Exception as e:
                # 单个父视频失败不影响主流程
                self._context.warnings.append(e)
                logger.warning(f"{source.name}: 相关推荐失败 aid={aid}: {e}")
                continue

            for r in related[:related_max]:
                raid = _extract_aid(r.url)
                if raid and raid in seen_aids:
                    continue  # ① 已被其他父视频推荐过
                if self.dedup.is_duplicate(r):
                    continue  # ② 数据库/本运行已存在（URL 精确 + SimHash）
                if not self._is_acceptable(source, fetcher, budget, r, title_only=True):
                    continue  # ③ 标题未命中 → 回退标签兜底（共享预算）
                if not self._filter_by_stats(source, r):
                    continue  # ③.5 热度指标不在配置区间 → 不收录
                if r.url in {a.url for a in new_articles + added}:
                    continue
                if raid:
                    seen_aids.add(raid)
                added.append(r)
                if len(added) >= articles_max:
                    break
            if len(added) >= articles_max:
                break

        if added:
            logger.info(f"{source.name}: 相关推荐扩展新增 {len(added)} 篇")
            return new_articles + added
        return new_articles

    def _make_tag_budget(self, source: CrawlSource) -> Optional[_TagBudget]:
        """为 B站 API 源创建标签接口预算；非 B站源/未配置 tags_api 返回 None。

        None 表示该源不启用标签兜底，走原过滤逻辑。
        """
        params = source.api_params or {}
        if source.type != SourceType.API or not params.get("tags_api"):
            return None
        try:
            limit = int(params.get("tags_max", 30))
        except (TypeError, ValueError):
            limit = 30
        return _TagBudget(limit)

    def _tags_delay(self, source: CrawlSource) -> float:
        """标签接口调用间隔（限流），非法配置回退全局 request_delay。"""
        params = source.api_params or {}
        try:
            return float(params.get("tags_delay", self.config.crawler.request_delay))
        except (TypeError, ValueError):
            return float(self.config.crawler.request_delay)

    def _tags_pass(
        self, source: CrawlSource, fetcher, budget: _TagBudget, article: Article
    ) -> bool:
        """调标签接口判断视频是否命中（预算 + 限流 + aid 提取）。

        - 视频无 aid（cheese 付费/b23 短链）→ 不耗预算直接 False
        - 预算耗尽 → 直接 False（不 sleep 不调用）
        - 标签接口异常/空 → False（预算已扣，按风控口径计次）
        """
        aid = _extract_aid(article.url)
        if not aid:
            return False
        if not budget.acquire():
            logger.info(f"{source.name}: 标签预算耗尽，剩余标题未命中视频直接抛弃")
            return False
        time.sleep(self._tags_delay(source))  # 限流：每次调用前等待
        try:
            tags = fetcher.fetch_tags(source, aid)
        except Exception as e:
            self._context.warnings.append(e)
            logger.warning(f"{source.name}: 标签请求异常 aid={aid}: {e}")
            return False
        if not tags:
            return False
        if self.keyword_filter.is_relevant_tags(tags):
            logger.info(f"{source.name}: 标签命中 aid={aid} tags={tags}")
            return True
        return False

    def _filter_by_stats(self, source: CrawlSource, article: Article) -> bool:
        """按数据源 api_params.filter 区间过滤 B 站热度指标。

        - 未配置 filter → 全部放行（零影响）
        - 某指标无数据（如搜索接口无 coin）→ 该指标放行，不误杀
        - 某指标超出区间 → False（区间外的不收录）
        """
        flt = (source.api_params or {}).get("filter") or {}
        if not flt:
            return True
        stats = article.stats or {}
        for key, bounds in flt.items():
            if key not in ("play", "like", "coin", "favorite") or not isinstance(
                bounds, dict
            ):
                continue
            val = stats.get(key)
            if val is None:
                continue  # 无该指标数据 → 不误杀，放行
            try:
                mn = bounds.get("min")
                mx = bounds.get("max")
                if mn is not None and val < int(mn):
                    return False
                if mx is not None and val > int(mx):
                    return False
            except (TypeError, ValueError):
                continue
        return True

    def _is_acceptable(
        self,
        source: CrawlSource,
        fetcher,
        budget,
        article: Article,
        title_only: bool = False,
    ) -> bool:
        """统一的"标题或标签含主题词"判断。

        - 快速通道（零预算）：列表页用 is_relevant（含搜索 API 自带 tag，
          已在 content_text 里）；相关推荐用 is_relevant_title（仅标题）。
          命中即通过，不消耗预算。
        - 兜底通道（有预算 + 有限流）：调标签接口，标签命中同等通过。
          非 B站源 / 未配置 tags_api → budget 为 None → 原逻辑（不兜底）。
        """
        if title_only:
            fast = self.keyword_filter.is_relevant_title(article)
        else:
            fast = self.keyword_filter.is_relevant(article)
        if fast:
            return True
        # 标题/content_text 未命中 → 回退完整标签
        if budget is None or not isinstance(fetcher, ApiFetcher):
            return False
        return self._tags_pass(source, fetcher, budget, article)

    def run_all(
        self,
        source_list: Optional[list[CrawlSource]] = None,
        trigger: str = "scheduled",
    ) -> int:
        """执行所有启用的数据源。

        Args:
            source_list: 自定义源列表；None 时读 data/sources.json
            trigger: 触发方式，传递给每个 run_source
        """
        if source_list is None:
            sources_data = load_sources()
            source_list = [
                CrawlSource(**s) for s in sources_data if s.get("enabled", True)
            ]

        total = 0
        for source in source_list:
            if not source.enabled:
                continue
            count = self.run_source(source, trigger=trigger)
            total += count

        return total

    def build_and_send_digest(self, hours: int = 24):
        """构建日报并发送到所有启用的通知器。

        增量窗口：从上次日报创建时刻（UTC）起选取新文章，避免 9:00/18:00
        两次日报重复展示同一批内容；从未发过日报时回退到最近 hours 小时。
        """
        last_sent = self.digest_repo.get_last_created_at()
        if last_sent:
            articles = self.article_repo.get_articles_since(since=last_sent)
            logger.info(f"日报增量窗口: 上次 {last_sent} 起，命中 {len(articles)} 篇")
        else:
            articles = self.article_repo.get_recent(hours=hours)
            logger.info(f"日报首次: 回退最近 {hours}h，命中 {len(articles)} 篇")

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
        try:
            self.runs_repo.close()
        except Exception:
            pass

    def _record_metrics(
        self,
        source: str,
        success: bool,
        latency_ms: float,
        articles_count: int = 0,
        error: str = "",
    ):
        """记录抓取指标。"""
        if self.metrics:
            self.metrics.record_request(
                source=source,
                success=success,
                latency_ms=latency_ms,
                articles_count=articles_count,
                error=error,
            )


def _elapsed_ms(start_time: float) -> float:
    """计算从 start_time 到现在的毫秒数。"""
    return (time.time() - start_time) * 1000
