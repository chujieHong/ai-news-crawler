"""文章去重器 — URL 精确去重 + 内容指纹近似去重。"""

import hashlib
from typing import Optional

from crawler.storage.models import Article


class Deduplicator:
    """文章去重，支持 URL 和内容指纹两种方式。"""

    def __init__(self, method: str = "url_simhash", simhash_threshold: int = 3):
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
        self._seen_urls: set[str] = set()
        self._seen_fingerprints: list[tuple[str, int]] = []  # (fingerprint, hash_int)

    def is_duplicate(self, article: Article) -> bool:
        """判断文章是否重复。"""
        if self.method in ("url", "url_simhash"):
            if self._check_url(article):
                return True

        if self.method in ("simhash", "url_simhash"):
            if self._check_simhash(article):
                return True

        return False

    def mark_seen(self, article: Article):
        """标记文章为已见。"""
        if self.method in ("url", "url_simhash"):
            self._seen_urls.add(article.url)

        if self.method in ("simhash", "url_simhash"):
            fp = self._compute_fingerprint(article.content_text)
            if fp:
                hash_int = int(fp, 16)
                self._seen_fingerprints.append((fp, hash_int))

    def _check_url(self, article: Article) -> bool:
        return article.url in self._seen_urls

    def _check_simhash(self, article: Article) -> bool:
        fp = self._compute_fingerprint(article.content_text)
        if not fp:
            return False

        hash_int = int(fp, 16)
        for _, seen_int in self._seen_fingerprints:
            distance = self._hamming_distance(hash_int, seen_int)
            if distance <= self.simhash_threshold:
                return True
        return False

    def _compute_fingerprint(self, text: str) -> Optional[str]:
        """计算文本的 SimHash 指纹（简化版：取 MD5 前 16 位）。"""
        if not text:
            return None
        return hashlib.md5(text.encode("utf-8")).hexdigest()[:16]

    @staticmethod
    def _hamming_distance(h1: int, h2: int) -> int:
        """计算两个哈希值的海明距离。"""
        xor = h1 ^ h2
        return bin(xor).count("1")

    def load_existing(self, urls: list[str], fingerprints: list[str]):
        """从已有数据加载已见集合。"""
        self._seen_urls.update(urls)
        for fp in fingerprints:
            if fp:
                try:
                    hash_int = int(fp, 16)
                    self._seen_fingerprints.append((fp, hash_int))
                except ValueError:
                    continue
