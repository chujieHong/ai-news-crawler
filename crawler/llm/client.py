"""统一 LLM 客户端 — DeepSeek 主 + 豆包备，双 Provider 容错。"""

import json
import logging
import os
from typing import Optional

from openai import OpenAI

logger = logging.getLogger(__name__)


class LLMClient:
    """LLM 客户端，按优先级依次尝试各提供商。"""

    def __init__(self, config: Optional[dict] = None):
        cfg = config or {}
        self.provider_order = cfg.get("provider_order", ["deepseek", "volcengine"])
        self._providers: list[OpenAI] = []
        self._models: dict[str, str] = {}
        self._init_providers(cfg)

    def _init_providers(self, cfg: dict):
        """初始化所有 LLM 提供商。"""
        provider_configs = {
            "deepseek": {
                "api_key": cfg.get("deepseek", {}).get("api_key") or os.getenv("DEEPSEEK_API_KEY", ""),
                "base_url": cfg.get("deepseek", {}).get("base_url", "https://api.deepseek.com"),
                "model": cfg.get("deepseek", {}).get("model", "deepseek-chat"),
            },
            "volcengine": {
                "api_key": cfg.get("volcengine", {}).get("api_key") or os.getenv("VOLCENGINE_API_KEY", ""),
                "base_url": cfg.get("volcengine", {}).get("base_url", "https://ark.cn-beijing.volces.com/api/v1"),
                "model": cfg.get("volcengine", {}).get("model", "doubao-seed-2-0-code-preview-260215"),
            },
        }

        for name in self.provider_order:
            pc = provider_configs.get(name)
            if pc and pc["api_key"]:
                client = OpenAI(
                    api_key=pc["api_key"],
                    base_url=pc["base_url"],
                    timeout=cfg.get("timeout", 60),
                )
                self._providers.append(client)
                self._models[client.base_url] = pc["model"]
                logger.info(f"LLM 提供商已加载: {name} ({pc['model']})")

        if not self._providers:
            logger.warning("未配置任何 LLM 提供商，请检查 .env 文件中的 API Key")

    def chat(self, messages: list[dict], max_tokens: int = 1024,
             temperature: float = 0.3, json_mode: bool = False) -> str:
        """发送对话请求，自动容错切换提供商。

        Args:
            messages: 消息列表（OpenAI 格式）
            max_tokens: 最大输出 token 数
            temperature: 温度
            json_mode: 是否返回 JSON 格式

        Returns:
            模型回复文本
        """
        if not self._providers:
            raise RuntimeError("没有可用的 LLM 提供商")

        kwargs = dict(
            max_tokens=max_tokens,
            temperature=temperature,
        )
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        last_error = None
        for client in self._providers:
            model = self._models.get(client.base_url, "unknown")
            try:
                resp = client.chat.completions.create(
                    model=model,
                    messages=messages,
                    **kwargs,
                )
                return resp.choices[0].message.content or ""

            except Exception as e:
                last_error = e
                logger.warning(f"LLM 提供商 {client.base_url} 请求失败: {e}")
                continue

        raise RuntimeError(f"所有 LLM 提供商均失败: {last_error}")

    def is_available(self) -> bool:
        return len(self._providers) > 0
