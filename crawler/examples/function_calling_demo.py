"""
Function Calling 演示 —— 和 MCP 的对比
直接在代码里定义函数，AI 自动选择调用哪个
"""

import math
import json
import os
from openai import OpenAI

# DeepSeek API（和你的 Claude Code 用同一个供应商）
# 从环境变量读取，运行前先设置 DEEPSEEK_API_KEY（不要在代码里硬编码密钥）
client = OpenAI(
    api_key=os.environ.get("DEEPSEEK_API_KEY", ""),
    base_url="https://api.deepseek.com",
)

# ═══════════════════════════════════════
# 第一步：定义你自己的工具函数（不需要 MCP！）
# ═══════════════════════════════════════

def get_weather(city: str) -> dict:
    """模拟查天气"""
    data = {
        "北京": {"temp": 32, "weather": "晴"},
        "上海": {"temp": 35, "weather": "多云"},
        "深圳": {"temp": 30, "weather": "阵雨"},
    }
    return data.get(city, {"temp": 25, "weather": "未知"})


def calculate(expression: str) -> str:
    """执行数学计算"""
    try:
        result = eval(expression, {"__builtins__": None}, {"sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "pi": math.pi})
        return str(result)
    except Exception as e:
        return f"计算错误: {e}"


# ═══════════════════════════════════════
# 第二步：把函数描述给 AI（这是关键！）
# ═══════════════════════════════════════

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "查询指定城市的天气",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {"type": "string", "description": "城市名，如 北京"}
                },
                "required": ["city"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "calculate",
            "description": "执行数学计算，支持加减乘除、sqrt、sin、cos、pi",
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {"type": "string", "description": "数学表达式，如 3*7+2"}
                },
                "required": ["expression"]
            }
        }
    }
]

# ═══════════════════════════════════════
# 第三步：主循环 —— AI 自己决定调用哪个函数
# ═══════════════════════════════════════

def run_conversation(user_message: str):
    print(f"\n你: {user_message}")
    print("-" * 40)

    messages = [{"role": "user", "content": user_message}]
    available_functions = {
        "get_weather": get_weather,
        "calculate": calculate,
    }

    # 第一轮：AI 决定要不要调工具
    response = client.chat.completions.create(
        model="deepseek-chat",
        messages=messages,
        tools=TOOLS,
    )

    msg = response.choices[0].message

    if msg.tool_calls:
        # AI 决定调用工具！
        for tool_call in msg.tool_calls:
            func_name = tool_call.function.name
            args = json.loads(tool_call.function.arguments)

            print(f"AI 选择了工具: {func_name}({args})")

            # 执行工具函数（本地执行，不经过 MCP！）
            func = available_functions[func_name]
            result = func(**args)
            print(f"工具返回: {result}")

            # 把结果塞回对话，AI 继续回答
            messages.append(msg)
            messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": json.dumps(result, ensure_ascii=False)
            })

        # 第二轮：AI 根据工具结果给出最终回答
        final = client.chat.completions.create(
            model="deepseek-chat",
            messages=messages,
        )
        print(f"\nAI 最终回答: {final.choices[0].message.content}")
    else:
        print(f"AI 直接回答: {msg.content}")


# ═══════════════════════════════════════
# 演示
# ═══════════════════════════════════════

if __name__ == "__main__":
    print("=" * 50)
    print("Function Calling 演示")
    print("=" * 50)

    # 场景1：需要查天气
    run_conversation("北京今天天气怎么样？")

    # 场景2：需要计算
    run_conversation("帮我算一下 sqrt(100) + 3*7")

    # 场景3：AI 自己决定不需要工具
    run_conversation("你好，Python 是什么？")
