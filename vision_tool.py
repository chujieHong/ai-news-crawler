"""
多模态图片解析工具
当 Claude Code 的 Read 工具无法解析图片时，用此工具调用支持 vision 的 API。
用法: python vision_tool.py <图片路径> [可选prompt]
"""

import base64
import json
import sys
import os
from pathlib import Path
from openai import OpenAI


# ═══════════════════════════════════════
# 多模态 API 供应商配置（按优先级排序）
# ═══════════════════════════════════════

PROVIDERS = {
    "volcengine": {
        "name": "火山引擎/豆包",
        "api_key": os.environ.get(
            "VOLCENGINE_API_KEY",
            "ark-c2a22cf1-0b07-46ae-aa15-5b8f799fe66d-7b30b"
        ),
        "base_url": "https://ark.cn-beijing.volces.com/api/v1",
        "model": "doubao-seed-2-0-code-preview-260215",
    },
    "gemini": {
        "name": "Google Gemini",
        "api_key": os.environ.get("GEMINI_API_KEY", ""),
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "model": "gemini-2.0-flash",
    },
}


def get_available_provider():
    """返回第一个配置了有效 API key 的供应商"""
    for key, cfg in PROVIDERS.items():
        if cfg["api_key"] and len(cfg["api_key"]) > 10:
            return key, cfg
    return None, None


def image_to_base64(image_path: str) -> str:
    """图片转 base64"""
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def get_mime_type(image_path: str) -> str:
    """根据扩展名返回 MIME 类型"""
    ext = Path(image_path).suffix.lower()
    return {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".gif": "image/gif",
        ".webp": "image/webp",
        ".bmp": "image/bmp",
    }.get(ext, "image/png")


def analyze_image(
    image_path: str,
    prompt: str = "请详细描述这张图片的内容，包括所有文字信息。如果是代码截图，请逐行还原代码。",
) -> dict:
    """
    调用多模态 API 分析图片
    返回 {"success": bool, "text": str, "provider": str, "model": str}
    """
    provider_key, provider_cfg = get_available_provider()

    if not provider_cfg:
        return {
            "success": False,
            "text": "错误：没有配置可用的多模态 API。请在 PROVIDERS 中填写 API key。",
            "provider": "none",
            "model": "none",
        }

    b64_data = image_to_base64(image_path)
    mime_type = get_mime_type(image_path)

    client = OpenAI(
        api_key=provider_cfg["api_key"],
        base_url=provider_cfg["base_url"],
    )

    try:
        response = client.chat.completions.create(
            model=provider_cfg["model"],
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:{mime_type};base64,{b64_data}"
                            },
                        },
                        {"type": "text", "text": prompt},
                    ],
                }
            ],
            max_tokens=4096,
        )

        return {
            "success": True,
            "text": response.choices[0].message.content,
            "provider": provider_cfg["name"],
            "model": provider_cfg["model"],
        }

    except Exception as e:
        return {
            "success": False,
            "text": f"API 调用失败: {e}",
            "provider": provider_cfg["name"],
            "model": provider_cfg["model"],
        }


# ═══════════════════════════════════════
# CLI
# ═══════════════════════════════════════

def main():
    if len(sys.argv) < 2:
        print("用法: python vision_tool.py <图片路径> [可选prompt]")
        print("示例: python vision_tool.py screenshot.png")
        print('      python vision_tool.py photo.jpg "这张图里有什么文字？"')
        sys.exit(1)

    image_path = sys.argv[1]
    if not os.path.exists(image_path):
        print(f"错误: 文件不存在 - {image_path}")
        sys.exit(1)

    custom_prompt = sys.argv[2] if len(sys.argv) > 2 else None
    prompt = custom_prompt or "请详细描述这张图片的内容，包括所有文字信息。"

    print(f"图片: {image_path}")
    print(f"正在调用多模态 API...")
    print("-" * 50)

    result = analyze_image(image_path, prompt)

    if result["success"]:
        print(f"[供应商: {result['provider']} | 模型: {result['model']}]")
        print("-" * 50)
        print(result["text"])
    else:
        print(result["text"])

    print("-" * 50)


if __name__ == "__main__":
    main()
