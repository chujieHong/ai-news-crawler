"""
通过 DeepSeek Vision API 解析图片，返回文字描述。
用法: python image_to_text.py <图片路径> [可选prompt]
"""

import base64
import sys
import os
from openai import OpenAI

# DeepSeek API 配置
DEEPSEEK_API_KEY = os.environ.get(
    "ANTHROPIC_AUTH_TOKEN",
    "sk-403880595ac24fb6b1cf0d2c921f18a5"
)
DEEPSEEK_BASE_URL = "https://api.deepseek.com"

MODEL = "deepseek-chat"  # DeepSeek 的 vision 模型


def image_to_base64(image_path: str) -> str:
    """将图片文件转为 base64 字符串"""
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def get_mime_type(image_path: str) -> str:
    """根据扩展名返回 MIME 类型"""
    ext = os.path.splitext(image_path)[1].lower()
    mime_map = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".gif": "image/gif",
        ".webp": "image/webp",
    }
    return mime_map.get(ext, "image/png")


def analyze_image(image_path: str, prompt: str = "请详细描述这张图片的内容，包括所有文字信息。") -> str:
    """调用 DeepSeek API 分析图片"""
    client = OpenAI(
        api_key=DEEPSEEK_API_KEY,
        base_url=DEEPSEEK_BASE_URL,
    )

    b64_data = image_to_base64(image_path)
    mime_type = get_mime_type(image_path)

    response = client.chat.completions.create(
        model=MODEL,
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
                    {
                        "type": "text",
                        "text": prompt,
                    },
                ],
            }
        ],
        max_tokens=4096,
    )

    return response.choices[0].message.content


def main():
    if len(sys.argv) < 2:
        print("用法: python image_to_text.py <图片路径> [可选prompt]")
        sys.exit(1)

    image_path = sys.argv[1]
    if not os.path.exists(image_path):
        print(f"错误: 文件不存在 - {image_path}")
        sys.exit(1)

    custom_prompt = sys.argv[2] if len(sys.argv) > 2 else None
    default_prompt = "请详细描述这张图片的内容，包括所有文字信息。如果是代码截图，请逐行还原代码。"
    prompt = custom_prompt or default_prompt

    print(f"正在分析图片: {image_path}")
    print("-" * 50)

    result = analyze_image(image_path, prompt)

    print(result)
    print("-" * 50)
    print("分析完成")


if __name__ == "__main__":
    main()
