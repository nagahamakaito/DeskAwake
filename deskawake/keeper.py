"""Windows の画面ロックおよびスリープを防止するエンジンモジュール。

注意:
    Windows API の SetThreadExecutionState は「スレッド単位」で状態が保持されるため、
    有効化（update）と解除（release）は必ず同一スレッド（通常はメインスレッド）から呼び出すこと。
"""

from __future__ import annotations

import ctypes
import sys
import time
from ctypes import wintypes
from typing import Protocol

from deskawake.config import KeepMethod

# Windows SetThreadExecutionState フラグ定数
ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002

# SendInput 用定数
INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
MOUSEEVENTF_MOVE = 0x0001
VK_F15 = 0x7E


class AwakeBackend(Protocol):
    """OS固有のロック防止処理を切り離すためのプロトコル。"""

    def set_execution_state(self, flags: int) -> bool:
        """実行状態フラグを設定する。"""
        ...

    def send_f15_key(self) -> bool:
        """F15 キーの押下・解放イベントを送信する。"""
        ...

    def jiggle_mouse(self) -> bool:
        """マウスカーソルを 1px 動かして元に戻す。"""
        ...


# 64bit Windows でも正しい構造体サイズとなるよう ULONG_PTR 等を定義
if sys.platform == "win32":
    ULONG_PTR = ctypes.c_uint64 if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_uint32

    class _MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", wintypes.LONG),
            ("dy", wintypes.LONG),
            ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class _KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class _HARDWAREINPUT(ctypes.Structure):
        _fields_ = [
            ("uMsg", wintypes.DWORD),
            ("wParamL", wintypes.WORD),
            ("wParamH", wintypes.WORD),
        ]

    class _INPUT_UNION(ctypes.Union):
        _fields_ = [
            ("mi", _MOUSEINPUT),
            ("ki", _KEYBDINPUT),
            ("hi", _HARDWAREINPUT),
        ]

    class _INPUT(ctypes.Structure):
        _fields_ = [
            ("type", wintypes.DWORD),
            ("union", _INPUT_UNION),
        ]


class Win32AwakeBackend:
    """Windows API（kernel32 / user32）を使用した実環境向けバックエンド。"""

    def __init__(self) -> None:
        self._is_windows = sys.platform == "win32"

    def set_execution_state(self, flags: int) -> bool:
        if not self._is_windows:
            return False
        result = ctypes.windll.kernel32.SetThreadExecutionState(wintypes.DWORD(flags))
        return result != 0

    def send_f15_key(self) -> bool:
        if not self._is_windows:
            return False
        inputs = (_INPUT * 2)()
        inputs[0].type = INPUT_KEYBOARD
        inputs[0].union.ki = _KEYBDINPUT(wVk=VK_F15, wScan=0, dwFlags=0, time=0, dwExtraInfo=0)
        inputs[1].type = INPUT_KEYBOARD
        inputs[1].union.ki = _KEYBDINPUT(wVk=VK_F15, wScan=0, dwFlags=KEYEVENTF_KEYUP, time=0, dwExtraInfo=0)
        sent = ctypes.windll.user32.SendInput(2, inputs, ctypes.sizeof(_INPUT))
        return sent == 2

    def jiggle_mouse(self) -> bool:
        if not self._is_windows:
            return False
        inputs = (_INPUT * 2)()
        inputs[0].type = INPUT_MOUSE
        inputs[0].union.mi = _MOUSEINPUT(dx=1, dy=0, mouseData=0, dwFlags=MOUSEEVENTF_MOVE, time=0, dwExtraInfo=0)
        inputs[1].type = INPUT_MOUSE
        inputs[1].union.mi = _MOUSEINPUT(dx=-1, dy=0, mouseData=0, dwFlags=MOUSEEVENTF_MOVE, time=0, dwExtraInfo=0)
        sent = ctypes.windll.user32.SendInput(2, inputs, ctypes.sizeof(_INPUT))
        return sent == 2


class AwakeKeeper:
    """画面ロック防止の有効・無効状態を管理し、定期的にOSへシグナルを送るクラス。"""

    def __init__(
        self,
        backend: AwakeBackend | None = None,
        clock=time.monotonic,
    ) -> None:
        self._backend: AwakeBackend = backend or Win32AwakeBackend()
        self._clock = clock
        self._active: bool = False
        self._last_keepalive_at: float = -1e9

    @property
    def is_active(self) -> bool:
        """現在ロック防止が有効状態であるかを返す。"""
        return self._active

    def update(self, should_keep_awake: bool, method: KeepMethod, interval_seconds: int) -> None:
        """判定結果に応じて画面ロック防止状態を更新・維持する。"""
        now = self._clock()
        if should_keep_awake:
            became_active = not self._active
            elapsed = now - self._last_keepalive_at
            if became_active or elapsed >= interval_seconds:
                self._backend.set_execution_state(
                    ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
                )
                if method == "f15_key":
                    self._backend.send_f15_key()
                elif method == "mouse_jiggle":
                    self._backend.jiggle_mouse()
                self._last_keepalive_at = now
            self._active = True
        else:
            if self._active:
                self.release()

    def release(self) -> None:
        """画面ロック防止を解除し、OSの通常省電力動作へ戻す。"""
        self._backend.set_execution_state(ES_CONTINUOUS)
        self._active = False
        self._last_keepalive_at = -1e9
