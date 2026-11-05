"""把异常 / 错误消息归类为标准错误码，写入 crawl_runs.error_code。

设计：
- 不引入新依赖，仅用 requests 的异常类 + 字符串扫描
- B 站业务 code 走精确匹配（"-412" / "code: -412" / "code\":-412"）
- 分类后供前端做饼图统计
"""
from __future__ import annotations

import re
from typing import Optional

from crawler.storage.models import ErrorCode

# B 站业务 code 数字 → ErrorCode 映射
_BIZ_CODE_MAP = {
    "-412": ErrorCode.BIZ_RISK,
    "-403": ErrorCode.BIZ_FORBIDDEN,
}


def classify(exc_or_msg: object) -> str:
    """返回 ErrorCode 字符串。

    输入可以是：
    - Exception 实例（requests.Timeout / ConnectionError / HTTPError 等）
    - 任意对象（被 str() 后扫描）
    """
    if exc_or_msg is None:
        return ErrorCode.UNKNOWN

    # 1. requests 异常类型优先（最准确）
    try:
        import requests
        if isinstance(exc_or_msg, requests.Timeout):
            return ErrorCode.TIMEOUT
        if isinstance(exc_or_msg, requests.ConnectionError):
            return ErrorCode.CONNECTION
        if isinstance(exc_or_msg, requests.HTTPError):
            resp = getattr(exc_or_msg, "response", None)
            if resp is not None:
                status = resp.status_code
                if 400 <= status < 500:
                    return ErrorCode.HTTP_4XX
                if status >= 500:
                    return ErrorCode.HTTP_5XX
    except ImportError:
        pass

    msg = str(exc_or_msg)
    if not msg:
        return ErrorCode.UNKNOWN

    low = msg.lower()

    # 2. 网络类
    if "timeout" in low or "timed out" in low:
        return ErrorCode.TIMEOUT
    if "connection" in low and ("error" in low or "refused" in low or "reset" in low):
        return ErrorCode.CONNECTION
    if "connectionerror" in low:
        return ErrorCode.CONNECTION

    # 3. B 站业务 code（-412 风控 / -403 封禁）
    #    匹配 "code: -412" / '"code":-412' / 'code=-412' 等
    biz = _extract_biz_code(msg)
    if biz is not None:
        return _BIZ_CODE_MAP.get(biz, ErrorCode.BIZ_OTHER)
    # 4. HTTP 状态码（兜底）
    m = re.search(r"\b(4\d{2}|5\d{2})\b", msg)
    if m:
        code = int(m.group(1))
        if 400 <= code < 500:
            return ErrorCode.HTTP_4XX
        if code >= 500:
            return ErrorCode.HTTP_5XX

    # 5. 业务自定义（按消息关键词）
    if "parse" in low or "extract" in low or "html" in low and "error" in low:
        return ErrorCode.PARSE
    if "llm" in low or "deepseek" in low or "volcengine" in low:
        return ErrorCode.LLM
    if "database" in low or "sqlite" in low or "integrity" in low:
        return ErrorCode.DB
    if "不支持" in msg or "unsupported" in low:
        return ErrorCode.UNSUPPORTED

    return ErrorCode.UNKNOWN


def _extract_biz_code(msg: str) -> Optional[str]:
    """从消息中提取 B 站业务 code（如 -412 / -403）。"""
    # 形如: code: -412 / "code":-412 / code=-412
    m = re.search(r'code["\s:=]+(-?\d{3,4})', msg, re.IGNORECASE)
    if m:
        return m.group(1)
    # 形如: -412 限流 / (-412) 出现在消息开头
    m = re.search(r"\((-?\d{3,4})\)", msg)
    if m:
        return m.group(1)
    return None
