"""Windows のスタートアップ登録および多重起動防止を管理するモジュール。"""

from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path

STARTUP_VBS_NAME = "DeskAwake_Startup.vbs"


def get_startup_folder() -> Path:
    """Windows のユーザー別スタートアップフォルダパスを返す。"""
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    return Path.home() / "AppData" / "Roaming" / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def get_startup_entry_path() -> Path:
    """自動起動用 VBScript ランチャーの配置パスを返す。"""
    return get_startup_folder() / STARTUP_VBS_NAME


def is_startup_enabled() -> bool:
    """現在 Windows スタートアップへの登録が有効かどうかを返す。"""
    return get_startup_entry_path().exists()


def _resolve_pythonw_executable() -> Path:
    """コンソール画面を表示しない pythonw.exe のパスを優先的に解決する。"""
    exe = Path(sys.executable)
    if exe.name.lower() == "python.exe":
        candidate = exe.with_name("pythonw.exe")
        if candidate.exists():
            return candidate
    return exe


def set_startup_enabled(enabled: bool, project_root: Path | None = None) -> tuple[bool, str]:
    """Windows スタートアップへの登録を有効化または解除する。

    Returns:
        `(成功フラグ, メッセージ)` のタプル。
    """
    entry_path = get_startup_entry_path()

    if not enabled:
        try:
            if entry_path.exists():
                entry_path.unlink()
            return True, "Windows 起動時の自動起動を解除しました。"
        except OSError as exc:
            return False, f"スタートアップ解除に失敗しました: {exc}"

    root = project_root or Path(__file__).resolve().parent.parent
    main_py = root / "main.py"
    if not main_py.exists():
        return False, f"エントリーポイントが見つかりません: {main_py}"

    pythonw = _resolve_pythonw_executable()
    # パス中のダブルクォートをエスケープして VBScript からコンソール非表示で起動
    vbs_content = (
        'Set WshShell = CreateObject("WScript.Shell")\n'
        f'WshShell.CurrentDirectory = "{root}"\n'
        f'WshShell.Run """{pythonw}"" ""{main_py}"" --minimized", 0, False\n'
    )
    try:
        entry_path.parent.mkdir(parents=True, exist_ok=True)
        entry_path.write_text(vbs_content, encoding="cp932", errors="replace")
        return True, "Windows 起動時の自動起動を有効にしました。"
    except OSError as exc:
        return False, f"スタートアップ登録に失敗しました: {exc}"


class SingleInstanceLock:
    """Windows 名前付きミューテックスを用いて多重起動を防止するクラス。"""

    def __init__(self, mutex_name: str = "Local\\DeskAwake_SingleInstance_Mutex") -> None:
        self._mutex_name = mutex_name
        self._handle = None

    def acquire(self) -> bool:
        """ロック取得を試み、既に別プロセスが起動中なら False を返す。"""
        if sys.platform != "win32":
            return True
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.CreateMutexW(None, False, self._mutex_name)
        if not handle:
            return True
        last_error = kernel32.GetLastError()
        self._handle = handle
        error_already_exists = 183
        if last_error == error_already_exists:
            kernel32.CloseHandle(handle)
            self._handle = None
            return False
        return True

    def release(self) -> None:
        """取得していたミューテックスを解放する。"""
        if sys.platform == "win32" and self._handle:
            ctypes.windll.kernel32.CloseHandle(self._handle)
            self._handle = None
