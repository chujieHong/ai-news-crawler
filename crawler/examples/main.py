def hello_world():
    """打印 Hello World 问候语"""
    print("Hello, World!")


def add(a: int, b: int) -> int:
    """两个数相加"""
    return a + b


if __name__ == "__main__":
    hello_world()
    print("1 + 2 =", add(1, 2))
