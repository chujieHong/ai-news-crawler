# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目概述

Python 学习与工具项目，包含命令行计算器、图片分析脚本等功能模块。

## 开发命令

```bash
# 运行入口模块
python main.py

# 运行计算器
python calculator.py

# 图片分析（需要支持 vision 的 API）
python image_to_text.py <图片路径>
```

本项目无构建步骤，无 linter，无测试框架。直接用 Python 3.12+ 运行。

## 架构

项目采用扁平结构，每个 `.py` 文件是独立的功能模块，无相互依赖：

- `main.py` — 项目入口，`hello_world()` 问候函数 + `add()` 加法函数
- `calculator.py` — `Calculator` 类，命令模式封装数学运算（四则、三角、对数），支持交互式 REPL 和历史记录
- `image_to_text.py` — DeepSeek API 图片分析，将图片转 base64 发送给 vision 模型

## Git 用户

- 用户名: `violet`
- 邮箱: `2280628443@qq.com`
