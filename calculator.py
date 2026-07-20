"""
一个功能完整的命令行计算器
支持：加、减、乘、除、幂运算、开方、三角函数、对数
"""

import math
from typing import Callable, Dict, Tuple


class Calculator:
    """计算器核心类"""

    def __init__(self):
        self.history: list = []
        self.operations: Dict[str, Tuple[Callable, str]] = {
            "+": (self.add, "加法"),
            "-": (self.subtract, "减法"),
            "*": (self.multiply, "乘法"),
            "/": (self.divide, "除法"),
            "**": (self.power, "幂运算"),
            "^": (self.power, "幂运算"),
            "sqrt": (self.sqrt, "平方根"),
            "sin": (self.sin, "正弦"),
            "cos": (self.cos, "余弦"),
            "tan": (self.tan, "正切"),
            "log": (self.log, "自然对数"),
            "log10": (self.log10, "常用对数"),
        }

    def add(self, a: float, b: float) -> float:
        """加法运算"""
        return a + b

    def subtract(self, a: float, b: float) -> float:
        """减法运算"""
        return a - b

    def multiply(self, a: float, b: float) -> float:
        """乘法运算"""
        return a * b

    def divide(self, a: float, b: float) -> float:
        """除法运算"""
        if b == 0:
            raise ValueError("除数不能为零")
        return a / b

    def power(self, a: float, b: float) -> float:
        """幂运算"""
        return a ** b

    def sqrt(self, a: float) -> float:
        """平方根"""
        if a < 0:
            raise ValueError("负数没有实数平方根")
        return math.sqrt(a)

    def sin(self, a: float) -> float:
        """正弦（角度制）"""
        return math.sin(math.radians(a))

    def cos(self, a: float) -> float:
        """余弦（角度制）"""
        return math.cos(math.radians(a))

    def tan(self, a: float) -> float:
        """正切（角度制）"""
        return math.tan(math.radians(a))

    def log(self, a: float) -> float:
        """自然对数"""
        if a <= 0:
            raise ValueError("对数的输入必须为正数")
        return math.log(a)

    def log10(self, a: float) -> float:
        """常用对数"""
        if a <= 0:
            raise ValueError("对数的输入必须为正数")
        return math.log10(a)

    def calculate(self, expression: str) -> float:
        """
        计算表达式
        支持格式：
        - "3 + 5"
        - "10 / 2"
        - "sqrt 16"
        - "sin 30"
        """
        parts = expression.strip().split()

        if len(parts) == 2:
            # 单参数运算
            op, a_str = parts
            a = float(a_str)
            func, name = self.operations.get(op, (None, None))
            if func is None:
                raise ValueError(f"未知操作: {op}")
            result = func(a)
            self.history.append(f"{op} {a} = {result}")
            return result
        elif len(parts) == 3:
            # 双参数运算
            a_str, op, b_str = parts
            a = float(a_str)
            b = float(b_str)
            func, name = self.operations.get(op, (None, None))
            if func is None:
                raise ValueError(f"未知操作: {op}")
            result = func(a, b)
            self.history.append(f"{a} {op} {b} = {result}")
            return result
        else:
            raise ValueError("输入格式错误，应为：'a op b' 或 'op a'")

    def show_history(self):
        """显示计算历史"""
        if not self.history:
            print("还没有计算记录")
            return
        print("\n=== 计算历史 ===")
        for i, record in enumerate(self.history, 1):
            print(f"{i}. {record}")
        print("================")


def main():
    """主程序"""
    calc = Calculator()

    print("=" * 50)
    print("       简易命令行计算器")
    print("=" * 50)
    print("\n支持的操作:")
    print("  双参数: +, -, *, /, ** (或 ^)")
    print("  单参数: sqrt, sin, cos, tan, log, log10")
    print("\n示例:")
    print('  2 + 3')
    print('  5 * 10')
    print('  sqrt 25')
    print('  sin 30')
    print("\n其他命令:")
    print("  history - 查看历史")
    print("  quit, exit - 退出")
    print("=" * 50)

    while True:
        try:
            expression = input("\n请输入表达式: ").strip()

            if expression.lower() in ("quit", "exit", "q"):
                print("再见！")
                break
            elif expression.lower() == "history":
                calc.show_history()
                continue
            elif not expression:
                continue

            result = calc.calculate(expression)
            print(f"结果: {result}")

        except ValueError as e:
            print(f"错误: {e}")
        except Exception as e:
            print(f"发生意外: {e}")


if __name__ == "__main__":
    main()
