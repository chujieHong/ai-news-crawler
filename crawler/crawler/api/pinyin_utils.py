"""拼音工具 — 为中文主题词提取拼音首字母，用于前端字母索引。"""


def get_first_letter(text: str) -> str:
    """返回字符串拼音首字母（大写）。

    中文 → 拼音首字母（通过 pypinyin）
    英文 → 首字母大写
    其他 → "#"

    Examples:
        get_first_letter("绝区零")   → "J"
        get_first_letter("原神")     → "Y"
        get_first_letter("elden ring") → "E"
        get_first_letter("123")      → "#"
    """
    if not text:
        return "#"

    first_char = text[0]

    # ASCII 英文字母：直接返回大写
    if "a" <= first_char.lower() <= "z":
        return first_char.upper()

    # 中文等非 ASCII 字符：尝试 pypinyin
    try:
        from pypinyin import Style, pinyin

        result = pinyin(first_char, style=Style.FIRST_LETTER)
        if result and result[0]:
            return result[0][0].upper()
    except ImportError:
        pass

    return "#"
