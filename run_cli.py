#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
术前安全约束求解预警系统 - CLI 运行脚本

提供便捷的 CLI 启动方式，支持跨平台编码处理
"""

import sys
import subprocess
from pathlib import Path


def main():
    """使用 subprocess 调用 src/cli.py"""
    # 获取项目根目录
    project_root = Path(__file__).parent

    # CLI 模块路径
    cli_module = project_root / "src" / "cli.py"

    if not cli_module.exists():
        print(f"错误：找不到 CLI 模块 {cli_module}", file=sys.stderr)
        sys.exit(1)

    # 传递所有命令行参数
    args = [sys.executable, str(cli_module)] + sys.argv[1:]

    # Windows 平台 UTF-8 编码处理
    if sys.platform == "win32":
        # 设置控制台编码为 UTF-8
        subprocess_encoding = "utf-8"
        # 使用 environment 传递编码设置
        env = {
            **subprocess.os.environ,
            "PYTHONIOENCODING": "utf-8",
        }
    else:
        subprocess_encoding = "utf-8"
        env = None

    try:
        # 使用 subprocess 调用 CLI
        result = subprocess.run(
            args,
            cwd=str(project_root),
            env=env,
            encoding=subprocess_encoding,
            errors="replace",
        )
        sys.exit(result.returncode)
    except Exception as e:
        print(f"启动 CLI 时出错：{e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
