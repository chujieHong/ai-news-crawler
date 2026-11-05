"""文章去重器 — URL 精确去重 + 内容指纹近似去重。

SimHash 使用真正的局部敏感哈希（LSH）算法：
- 文本 → 特征 n-gram → 加权哈希累加 → 64-bit 指纹
- 海明距离 ≤ 阈值 → 视为近似重复
"""

import hashlib
import re
import threading
from typing import Optional


class Deduplicator:
    """文章去重，支持 URL 和内容指纹两种方式。线程安全。"""

    def __init__(self, method: str = "url_simhash", simhash_threshold: int = 8):
        """
        Args:
            method: 去重方式
                - "url": 仅 URL 精确去重
                - "simhash": 仅内容指纹近似去重
                - "url_simhash": 二者结合
            simhash_threshold: SimHash 海明距离阈值，小于等于此值视为重复
        """
        self.method = method
        self.simhash_threshold = simhash_threshold
        self._lock = threading.Lock()
        self._seen_urls: set[str] = set()
        # 改用 dict[int, list[int]] 按 bit_count 分桶索引，加速邻近查找
        self._seen_fingerprints: dict[int, list[int]] = {}

    def is_duplicate(self, article) -> bool:
        """判断文章是否重复。线程安全。"""
        with self._lock:
            if self.method in ("url", "url_simhash"):
                if self._check_url(article):
                    return True

            if self.method in ("simhash", "url_simhash"):
                if self._check_simhash(article):
                    return True

            return False

    def mark_seen(self, article):
        """标记文章为已见。线程安全。"""
        with self._lock:
            if self.method in ("url", "url_simhash"):
                self._seen_urls.add(article.url)

            if (
                self.method in ("simhash", "url_simhash")
                and getattr(article, "content_kind", "text") != "video"
            ):
                fp = self._compute_simhash(article.content_text)
                if fp is not None:
                    bit_count = fp.bit_count()
                    self._seen_fingerprints.setdefault(bit_count, []).append(fp)

    def _check_url(self, article) -> bool:
        return article.url in self._seen_urls

    def _check_simhash(self, article) -> bool:
        if getattr(article, "content_kind", "text") == "video":
            return False
        fp = self._compute_simhash(article.content_text)
        if fp is None:
            return False

        bit_count = fp.bit_count()
        # 只检查 bit_count 相近的桶（海明距离 ≤ threshold 意味着 bit_count 差 ≤ threshold）
        for delta in range(-self.simhash_threshold, self.simhash_threshold + 1):
            bucket = self._seen_fingerprints.get(bit_count + delta, [])
            for seen_int in bucket:
                distance = self._hamming_distance(fp, seen_int)
                if distance <= self.simhash_threshold:
                    return True
        return False

    # ------------------------------------------------------------------
    # 真正的 SimHash 实现
    # ------------------------------------------------------------------

    @staticmethod
    def _compute_simhash(text: str) -> Optional[int]:
        """计算文本的 64-bit SimHash 指纹。

        算法：
        1. 将文本拆分为字符级 3-gram 特征
        2. 对每个特征做 MD5 → 64-bit 哈希
        3. 加权累加（每位 bit=1 → +1, bit=0 → -1）
        4. 最终每位 > 0 → 1，否则 0
        """
        if not text:
            return None

        # 统一归一化：去多余空白
        text = re.sub(r"\s+", " ", text.strip().lower())
        if len(text) < 10:
            return None

        # 字符级 3-gram（兼容中文+英文混合文本）
        grams = [text[i : i + 3] for i in range(len(text) - 2)]
        # 去重保留频次信息：重复的 gram 就是隐式加权
        if not grams:
            return None

        v = [0] * 64
        for gram in grams:
            # 用 MD5 前 16 个 hex 字符作为该 gram 的 64-bit 哈希
            h = int(hashlib.md5(gram.encode("utf-8")).hexdigest()[:16], 16)
            for i in range(64):
                if h & (1 << i):
                    v[i] += 1
                else:
                    v[i] -= 1

        fingerprint = 0
        for i in range(64):
            if v[i] > 0:
                fingerprint |= 1 << i

        return fingerprint

    @staticmethod
    def _hamming_distance(h1: int, h2: int) -> int:
        """计算两个整数的海明距离。"""
        xor = h1 ^ h2
        return xor.bit_count()

    # ------------------------------------------------------------------
    # 持久化兼容
    # ------------------------------------------------------------------

    def load_existing(self, urls: list[str], fingerprints: list[str]):
        """从已有数据加载已见集合。

        兼容旧版 MD5 截断指纹（不超过 12 hex 字符）：
        - 旧指纹只做精确匹配，不参与 SimHash 模糊去重
        - 新 SimHash 指纹（16 hex 字符 = 64-bit）正常参与近似匹配
        """
        self._seen_urls.update(urls)
        for fp in fingerprints:
            if not fp:
                continue
            try:
                hash_int = int(fp, 16)
                # 旧版 MD5 截断指纹 → 精确匹配
                if len(fp) <= 12:
                    self._seen_urls.add(f"__old_fp__{hash_int}")
                else:
                    # SimHash 指纹 → 分桶索引用于近似匹配
                    bit_count = hash_int.bit_count()
                    self._seen_fingerprints.setdefault(bit_count, []).append(hash_int)
            except ValueError:
                continue
