"""アプリケーション設定の定義と永続化を担当するモジュール。"""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Literal

# 動作モード:
# - auto: スケジュール（期間・時間帯・曜日・祝日）に従って自動制御
# - always_on: スケジュールを無視して常に画面ロック防止をON
# - off: 一時停止（画面ロック防止をOFF）
MasterMode = Literal["auto", "always_on", "off"]

# 曜日・祝日プリセット:
# - weekdays_only: 平日のみON（月〜金ON、土日祝OFF）
# - everyday: 毎日ON（土日祝含む）
# - weekends_holidays_only: 土日祝のみON
# - custom: 個別の曜日と祝日ルールで判定
DayPreset = Literal["weekdays_only", "everyday", "weekends_holidays_only", "custom"]

# 祝日の扱い:
# - exclude: 祝日はOFFにする（休日扱い）
# - follow_weekday: 曜日設定に従う（祝日を特別扱いしない）
# - always_on: 祝日は必ずONにする
HolidayBehavior = Literal["exclude", "follow_weekday", "always_on"]

# 画面ロック防止方式:
# - standard: SetThreadExecutionState のみ
# - f15_key: SetThreadExecutionState + 定期的な F15 キー送信
# - mouse_jiggle: SetThreadExecutionState + 微細なマウスカーソル移動
KeepMethod = Literal["standard", "f15_key", "mouse_jiggle"]

WEEKDAY_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
WEEKDAY_LABELS_JA = ["月", "火", "水", "木", "金", "土", "日"]

_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME_PATTERN = re.compile(r"^\d{2}:\d{2}$")


def default_weekdays_enabled() -> list[bool]:
    """デフォルトの曜日有効設定（月〜金のみ True、土日 False）を返す。"""
    return [True, True, True, True, True, False, False]


@dataclass
class AppConfig:
    """DeskAwake の設定を保持するデータクラス。"""

    # マスター動作モード
    master_mode: MasterMode = "auto"

    # 曜日・祝日設定
    day_preset: DayPreset = "weekdays_only"
    weekdays_enabled: list[bool] = field(default_factory=default_weekdays_enabled)
    holiday_behavior: HolidayBehavior = "exclude"

    # 期間設定（YYYY-MM-DD。空文字の場合は制限なし）
    use_date_range: bool = False
    start_date: str = ""
    end_date: str = ""

    # 時間帯設定（HH:MM）
    use_time_range: bool = True
    start_time: str = "09:00"
    end_time: str = "18:00"

    # 画面ロック防止エンジン設定
    keep_method: KeepMethod = "standard"
    interval_seconds: int = 30

    # UI・常駐設定
    start_minimized: bool = False
    appearance_mode: str = "System"

    def apply_day_preset(self, preset: DayPreset) -> None:
        """プリセット名に応じて曜日設定および祝日設定を一括更新する。"""
        self.day_preset = preset
        if preset == "weekdays_only":
            self.weekdays_enabled = [True, True, True, True, True, False, False]
            self.holiday_behavior = "exclude"
        elif preset == "everyday":
            self.weekdays_enabled = [True, True, True, True, True, True, True]
            self.holiday_behavior = "always_on"
        elif preset == "weekends_holidays_only":
            self.weekdays_enabled = [False, False, False, False, False, True, True]
            self.holiday_behavior = "always_on"

    def infer_day_preset(self) -> DayPreset:
        """現在の曜日・祝日設定から該当するプリセット名を推定する。"""
        if self.weekdays_enabled == [True, True, True, True, True, False, False] and self.holiday_behavior == "exclude":
            return "weekdays_only"
        if self.weekdays_enabled == [True, True, True, True, True, True, True] and self.holiday_behavior in (
            "always_on",
            "follow_weekday",
        ):
            return "everyday"
        if self.weekdays_enabled == [False, False, False, False, False, True, True] and self.holiday_behavior == "always_on":
            return "weekends_holidays_only"
        return "custom"

    def validate(self) -> list[str]:
        """設定値の妥当性を検証し、エラーメッセージのリストを返す（空なら正常）。"""
        errors: list[str] = []

        if self.use_date_range:
            parsed_start: date | None = None
            parsed_end: date | None = None
            if self.start_date.strip():
                parsed_start = parse_date_str(self.start_date.strip())
                if parsed_start is None:
                    errors.append("開始日は YYYY-MM-DD 形式で入力してください（例: 2026-12-01）。")
            if self.end_date.strip():
                parsed_end = parse_date_str(self.end_date.strip())
                if parsed_end is None:
                    errors.append("終了日は YYYY-MM-DD 形式で入力してください（例: 2026-12-31）。")
            if parsed_start and parsed_end and parsed_start > parsed_end:
                errors.append("終了日は開始日以降の日付を指定してください。")

        if self.use_time_range:
            if parse_time_str(self.start_time.strip()) is None:
                errors.append("開始時刻は HH:MM 形式で入力してください（例: 09:00）。")
            if parse_time_str(self.end_time.strip()) is None:
                errors.append("終了時刻は HH:MM 形式で入力してください（例: 18:00）。")

        if len(self.weekdays_enabled) != 7:
            errors.append("曜日設定が不正です。")

        if self.interval_seconds < 5 or self.interval_seconds > 300:
            errors.append("更新間隔は 5〜300 秒の範囲で指定してください。")

        return errors

    def to_dict(self) -> dict:
        """辞書形式へシリアライズする。"""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> AppConfig:
        """辞書から安全に AppConfig インスタンスを復元する（未知キーや型崩れを吸収）。"""
        defaults = cls()

        master_mode = data.get("master_mode", defaults.master_mode)
        if master_mode not in ("auto", "always_on", "off"):
            master_mode = defaults.master_mode

        day_preset = data.get("day_preset", defaults.day_preset)
        if day_preset not in ("weekdays_only", "everyday", "weekends_holidays_only", "custom"):
            day_preset = defaults.day_preset

        raw_weekdays = data.get("weekdays_enabled", defaults.weekdays_enabled)
        if isinstance(raw_weekdays, list) and len(raw_weekdays) == 7:
            weekdays_enabled = [bool(x) for x in raw_weekdays]
        else:
            weekdays_enabled = list(defaults.weekdays_enabled)

        holiday_behavior = data.get("holiday_behavior", defaults.holiday_behavior)
        if holiday_behavior not in ("exclude", "follow_weekday", "always_on"):
            holiday_behavior = defaults.holiday_behavior

        keep_method = data.get("keep_method", defaults.keep_method)
        if keep_method not in ("standard", "f15_key", "mouse_jiggle"):
            keep_method = defaults.keep_method

        try:
            interval_seconds = int(data.get("interval_seconds", defaults.interval_seconds))
        except (TypeError, ValueError):
            interval_seconds = defaults.interval_seconds
        interval_seconds = max(5, min(300, interval_seconds))

        appearance_mode = data.get("appearance_mode", defaults.appearance_mode)
        if appearance_mode not in ("System", "Dark", "Light"):
            appearance_mode = defaults.appearance_mode

        return cls(
            master_mode=master_mode,
            day_preset=day_preset,
            weekdays_enabled=weekdays_enabled,
            holiday_behavior=holiday_behavior,
            use_date_range=bool(data.get("use_date_range", defaults.use_date_range)),
            start_date=str(data.get("start_date", defaults.start_date) or "").strip(),
            end_date=str(data.get("end_date", defaults.end_date) or "").strip(),
            use_time_range=bool(data.get("use_time_range", defaults.use_time_range)),
            start_time=str(data.get("start_time", defaults.start_time) or defaults.start_time).strip(),
            end_time=str(data.get("end_time", defaults.end_time) or defaults.end_time).strip(),
            keep_method=keep_method,
            interval_seconds=interval_seconds,
            start_minimized=bool(data.get("start_minimized", defaults.start_minimized)),
            appearance_mode=appearance_mode,
        )


def parse_date_str(value: str) -> date | None:
    """`YYYY-MM-DD` 文字列を date に変換する。不正な場合は None を返す。"""
    if not _DATE_PATTERN.match(value):
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def parse_time_str(value: str) -> tuple[int, int] | None:
    """`HH:MM` 文字列を `(hour, minute)` に変換する。不正な場合は None を返す。"""
    if not _TIME_PATTERN.match(value):
        return None
    try:
        hour_str, minute_str = value.split(":")
        hour = int(hour_str)
        minute = int(minute_str)
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return (hour, minute)
        return None
    except ValueError:
        return None


def get_default_config_path() -> Path:
    """設定ファイル（config.json）の保存パスを返す。"""
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "DeskAwake" / "config.json"
    return Path.home() / ".deskawake" / "config.json"


def load_config(path: Path | None = None) -> AppConfig:
    """設定ファイルを読み込む。存在しない場合や破損時はデフォルト設定を返す。"""
    target_path = path or get_default_config_path()
    if not target_path.exists():
        return AppConfig()
    try:
        raw_text = target_path.read_text(encoding="utf-8")
        data = json.loads(raw_text)
        if isinstance(data, dict):
            return AppConfig.from_dict(data)
    except (OSError, json.JSONDecodeError):
        pass
    return AppConfig()


def save_config(config: AppConfig, path: Path | None = None) -> Path:
    """設定ファイルを JSON 形式で保存する。"""
    target_path = path or get_default_config_path()
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_text(
        json.dumps(config.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return target_path
