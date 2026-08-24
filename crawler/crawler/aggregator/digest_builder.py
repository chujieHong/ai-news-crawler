"""资讯日报构建器 — 将文章按主题分组汇总为 Digest。"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from crawler.config import Config
from crawler.llm.client import LLMClient
from crawler.llm.prompts import DIGEST_PROMPT
from crawler.storage.models import Article, Digest, DigestSection

logger = logging.getLogger(__name__)


class DigestBuilder:
    """构建日报/汇总对象。

    内容路径：按主题词分组 → 组内相关性降序 → 每组上限截断 → LLM 生成综述。
    分组与截断信息落在 digest.sections（渲染用）；digest.articles 保留
    扁平化全量（旧渲染逻辑向后兼容）。
    """

    GROUP_OTHER = "其他"

    # URL 追踪参数：去重时剥掉（如 B站搜索结果的 search_id 每次不同）
    _TRACKING_PARAMS = (
        "search_id", "search_query", "query_from", "spm_id_from",
        "from_source", "vd_source", "utm_source", "utm_medium", "wtsfrom",
    )

    def __init__(self, llm_client: Optional[LLMClient] = None,
                 topics: Optional[list[str]] = None):
        self.llm = llm_client or LLMClient()
        # 主题词来源：显式传入 > 运行时 config；都取不到则为空（全部进「其他」）
        if topics is None:
            try:
                topics = Config.load().interests.topics
            except Exception:
                topics = []
        self.topics = [t for t in (topics or []) if t and t.strip()]

    def build(self, articles: list[Article], period_hours: int = 24,
              title: str = "", max_total: int = 12,
              max_per_group: int = 5) -> Digest:
        """从文章列表构建 Digest，按主题分组 + 相关性排序 + 上限截断。"""
        now = datetime.now(timezone.utc)
        period_start = now - timedelta(hours=period_hours)
        period_end = now

        title = title or f"资讯日报 ({now.strftime('%m-%d')})"

        digest = Digest(
            title=title,
            period_start=period_start,
            period_end=period_end,
            articles=articles,
        )

        # 1. 按主题词顺序分组 + 组内排序 + 每组截断
        sections = self._group_by_topic(articles, max_per_group)

        # 2. 综合上限：多于 max_total 篇时按组顺序截断（每组已内部排序）
        digest.sections = self._cap_total(sections, max_total)

        # 3. LLM 综述（基于分组结构，而非随机前 N 篇）
        if self.llm.is_available() and articles:
            digest.summary = self._generate_summary(digest.sections)

        return digest

    def _cap_total(self, sections: list[DigestSection],
                   max_total: int) -> list[DigestSection]:
        """综合上限截断：按组顺序累计，超出部分整组/整篇舍弃。"""
        total = sum(len(s.articles) for s in sections)
        if total <= max_total:
            return sections
        trimmed: list[DigestSection] = []
        kept = 0
        for s in sections:
            take = min(len(s.articles), max(0, max_total - kept))
            if take <= 0:
                continue
            trimmed.append(DigestSection(title=s.title, articles=s.articles[:take]))
            kept += take
        logger.info(f"日报上限截断: {total} 篇 → {kept} 篇 (max_total={max_total})")
        return trimmed

    def _group_by_topic(self, articles: list[Article],
                        max_per_group: int) -> list[DigestSection]:
        """按主题词顺序分组并组内排序。

        每篇文章只入一个组：按给定主题词顺序取第一个命中的组；都不命中进「其他」。
        组内按 relevance_score 降序（无评分取 0.5），并列时新抓取优先。
        """
        buckets: dict[str, list[Article]] = {t: [] for t in self.topics}
        buckets[self.GROUP_OTHER] = []

        seen_urls: set[str] = set()
        for a in articles:
            norm = self._normalize_url(a.url or "")
            if norm:
                if norm in seen_urls:
                    continue
                seen_urls.add(norm)
            matched = next((t for t in self.topics if self._match_topic(a, t)), None)
            buckets[matched if matched else self.GROUP_OTHER].append(a)

        # 组内排序 + 每组截断
        sections = []
        for t in self.topics + [self.GROUP_OTHER]:
            group = buckets[t]
            if not group:
                continue
            group.sort(key=self._sort_key, reverse=True)
            sections.append(DigestSection(title=t, articles=group[:max_per_group]))
        return sections

    @staticmethod
    def _sort_key(a: Article) -> tuple:
        """组内排序键：相关性降序（无评分 0.5），并列时 fetched_at 新者优先。"""
        score = a.relevance_score if a.relevance_score is not None else 0.5
        ts = a.fetched_at if a.fetched_at else datetime.min.replace(tzinfo=timezone.utc)
        return (score, ts)

    @staticmethod
    def _normalize_url(url: str) -> str:
        """去掉 URL 追踪参数，作为去重键（如 B站搜索结果同视频 search_id 不同）。"""
        if not url or "?" not in url:
            return url
        base, _, qs = url.partition("?")
        kept = [
            p for p in qs.split("&") if p
            and p.split("=", 1)[0] not in DigestBuilder._TRACKING_PARAMS
        ]
        return base + ("?" + "&".join(kept) if kept else "")

    @staticmethod
    def _match_topic(article: Article, topic: str) -> bool:
        """文章是否命中某主题词：标题含主题词字面，或 LLM 关键词与主题词互含。"""
        t = topic.strip()
        if not t:
            return False
        if t in (article.title or ""):
            return True
        for kw in article.keywords:
            if kw and (t in kw or kw in t):
                return True
        return False

    def _generate_summary(self, sections: list[DigestSection]) -> str:
        """基于分组结构生成 ≤150 字分点综述。"""
        lines = []
        for s in sections:
            heads = "、".join(a.title for a in s.articles[:2])
            lines.append(f"- [{s.title}]({len(s.articles)}篇): {heads}")
        prompt = DIGEST_PROMPT.format(articles="\n".join(lines))
        try:
            return self.llm.chat(
                messages=[
                    {"role": "system", "content": "你是资讯日报编辑。"},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=256,
                temperature=0.3,
            )
        except Exception as e:
            logger.error(f"日报综述生成失败: {e}")
            return ""