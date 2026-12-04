"""DeskAwake のエントリーポイントモジュール。"""

from __future__ import annotations

import argparse
import sys
import tkinter as tk
from tkinter import messagebox

from deskawake.config import load_config
from deskawake.startup import SingleInstanceLock
from deskawake.ui import DeskAwakeApp


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """コマンドライン引数を解析する。"""
    parser = argparse.ArgumentParser(
        prog="DeskAwake",
        description="Windows インジケーター常駐型の画面ロック防止ツール",
    )
    parser.add_argument(
        "--minimized",
        action="store_true",
        help="ウィンドウを開かずにシステムトレイに格納した状態で起動する",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """アプリケーションを起動する。"""
    args = parse_args(argv)

    instance_lock = SingleInstanceLock()
    if not instance_lock.acquire():
        root = tk.Tk()
        root.withdraw()
        messagebox.showinfo(
            "DeskAwake",
            "DeskAwake はすでに起動しています。\n画面右下のシステムトレイ（インジケーター）をご確認ください。",
        )
        root.destroy()
        return 0

    try:
        config = load_config()
        app = DeskAwakeApp(
            initial_config=config,
            start_minimized=args.minimized,
        )
        app.mainloop()
    finally:
        instance_lock.release()
    return 0


if __name__ == "__main__":
    sys.exit(main())
