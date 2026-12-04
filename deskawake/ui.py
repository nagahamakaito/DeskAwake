"""CustomTkinter を用いた DeskAwake の設定・ステータス管理画面モジュール。"""

from __future__ import annotations

import calendar
from datetime import date
from tkinter import messagebox
from typing import Callable

import customtkinter as ctk
from PIL import ImageTk

from deskawake import __app_name__, __version__
from deskawake.config import (
    WEEKDAY_LABELS_JA,
    AppConfig,
    DayPreset,
    HolidayBehavior,
    KeepMethod,
    MasterMode,
    save_config,
)
from deskawake.keeper import AwakeKeeper
from deskawake.scheduler import ScheduleEvaluation, evaluate_schedule
from deskawake.startup import is_startup_enabled, set_startup_enabled
from deskawake.tray import SystemTrayController, TrayState, create_tray_icon_image

# 画面表示用の日本語ラベルと内部値のマッピング
_MASTER_MODE_TO_LABEL: dict[MasterMode, str] = {
    "auto": "スケジュール通り",
    "always_on": "強制ON",
    "off": "停止",
}
_LABEL_TO_MASTER_MODE: dict[str, MasterMode] = {v: k for k, v in _MASTER_MODE_TO_LABEL.items()}

_PRESET_TO_LABEL: dict[DayPreset, str] = {
    "weekdays_only": "平日のみ(土日祝OFF)",
    "everyday": "毎日",
    "weekends_holidays_only": "土日祝のみ",
    "custom": "カスタム",
}
_LABEL_TO_PRESET: dict[str, DayPreset] = {v: k for k, v in _PRESET_TO_LABEL.items()}

_HOLIDAY_TO_LABEL: dict[HolidayBehavior, str] = {
    "exclude": "祝日はOFF",
    "follow_weekday": "曜日通り",
    "always_on": "祝日もON",
}
_LABEL_TO_HOLIDAY: dict[str, HolidayBehavior] = {v: k for k, v in _HOLIDAY_TO_LABEL.items()}

_METHOD_TO_LABEL: dict[KeepMethod, str] = {
    "standard": "標準（Windows省電力制御のみ・推奨）",
    "f15_key": "強力（標準＋F15キー定期送信）",
    "mouse_jiggle": "強力（標準＋マウス微動）",
}
_LABEL_TO_METHOD: dict[str, KeepMethod] = {v: k for k, v in _METHOD_TO_LABEL.items()}

_APPEARANCE_TO_LABEL = {
    "System": "システムに合わせる",
    "Dark": "ダーク",
    "Light": "ライト",
}
_LABEL_TO_APPEARANCE = {v: k for k, v in _APPEARANCE_TO_LABEL.items()}


def _build_time_choices() -> list[str]:
    """時刻選択用の 30 分刻み候補リスト（00:00〜23:30）を生成する。"""
    choices: list[str] = []
    for hour in range(24):
        for minute in (0, 30):
            choices.append(f"{hour:02d}:{minute:02d}")
    return choices


class DeskAwakeApp(ctk.CTk):
    """DeskAwake のメインアプリケーションウィンドウ兼コントローラ。"""

    def __init__(self, initial_config: AppConfig, start_minimized: bool = False) -> None:
        super().__init__()

        self._config = initial_config
        self._keeper = AwakeKeeper()
        self._tray: SystemTrayController | None = None
        self._last_evaluation: ScheduleEvaluation | None = None
        self._is_quitting = False
        self._window_icon_photo = None
        self._suppress_form_events = False

        ctk.set_appearance_mode(self._config.appearance_mode)
        ctk.set_default_color_theme("blue")

        self.title(f"{__app_name__} v{__version__} - 画面ロック防止常駐ツール")
        self.geometry("600x760")
        self.minsize(540, 620)

        self._apply_window_icon()
        self._build_fonts()
        self._build_ui()
        self._load_config_into_form(self._config)

        # ウィンドウの × ボタンはアプリ終了ではなくトレイ格納とする
        self.protocol("WM_DELETE_WINDOW", self.hide_to_tray)

        # システムトレイ開始
        self._start_tray()

        # 初回判定と定期監視ループの開始
        self._tick()

        if start_minimized or self._config.start_minimized:
            self.after(50, self.hide_to_tray)

    def _apply_window_icon(self) -> None:
        """ウィンドウのタイトルバーおよびタスクバー用アイコンを設定する。"""
        try:
            pil_icon = create_tray_icon_image("active", size=64)
            self._window_icon_photo = ImageTk.PhotoImage(pil_icon)
            self.iconphoto(True, self._window_icon_photo)
        except Exception:
            pass

    def _build_fonts(self) -> None:
        """UI全体で使用する日本語向けフォントを定義する。"""
        family = "Yu Gothic UI"
        self._font_title = ctk.CTkFont(family=family, size=20, weight="bold")
        self._font_section = ctk.CTkFont(family=family, size=14, weight="bold")
        self._font_status = ctk.CTkFont(family=family, size=16, weight="bold")
        self._font_body = ctk.CTkFont(family=family, size=13)
        self._font_small = ctk.CTkFont(family=family, size=11)

    def _build_ui(self) -> None:
        """メイン画面のウィジェットを構築する。"""
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # === 上部：ヘッダー＆リアルタイムステータスカード ===
        header_frame = ctk.CTkFrame(self, corner_radius=12)
        header_frame.grid(row=0, column=0, padx=16, pady=(14, 8), sticky="ew")
        header_frame.grid_columnconfigure(0, weight=1)

        title_row = ctk.CTkFrame(header_frame, fg_color="transparent")
        title_row.grid(row=0, column=0, padx=16, pady=(12, 4), sticky="ew")
        title_row.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(title_row, text=f"{__app_name__}", font=self._font_title).grid(
            row=0, column=0, sticky="w"
        )
        self._today_label = ctk.CTkLabel(
            title_row,
            text="",
            font=self._font_small,
            text_color=("gray35", "gray70"),
        )
        self._today_label.grid(row=0, column=1, sticky="e")

        status_row = ctk.CTkFrame(header_frame, fg_color="transparent")
        status_row.grid(row=1, column=0, padx=16, pady=(2, 6), sticky="ew")
        status_row.grid_columnconfigure(1, weight=1)

        self._status_dot = ctk.CTkLabel(status_row, text="●", font=ctk.CTkFont(size=20))
        self._status_dot.grid(row=0, column=0, padx=(0, 8), sticky="w")

        self._status_title_label = ctk.CTkLabel(
            status_row,
            text="判定中...",
            font=self._font_status,
            anchor="w",
        )
        self._status_title_label.grid(row=0, column=1, sticky="ew")

        self._status_reason_label = ctk.CTkLabel(
            header_frame,
            text="",
            font=self._font_small,
            text_color=("gray30", "gray75"),
            anchor="w",
            wraplength=520,
            justify="left",
        )
        self._status_reason_label.grid(row=2, column=0, padx=16, pady=(0, 10), sticky="ew")

        self._master_mode_var = ctk.StringVar(value=_MASTER_MODE_TO_LABEL[self._config.master_mode])
        self._master_mode_seg = ctk.CTkSegmentedButton(
            header_frame,
            values=list(_MASTER_MODE_TO_LABEL.values()),
            variable=self._master_mode_var,
            command=self._on_master_mode_changed,
            font=self._font_body,
        )
        self._master_mode_seg.grid(row=3, column=0, padx=16, pady=(0, 14), sticky="ew")

        # === 中央：スクロール可能な詳細設定エリア ===
        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        scroll.grid(row=1, column=0, padx=10, pady=0, sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)

        self._build_day_holiday_card(scroll, row=0)
        self._build_period_time_card(scroll, row=1)
        self._build_options_card(scroll, row=2)

        # === 下部：フッターアクションバー ===
        footer = ctk.CTkFrame(self, corner_radius=0, fg_color="transparent")
        footer.grid(row=2, column=0, padx=16, pady=(6, 12), sticky="ew")
        footer.grid_columnconfigure(0, weight=1)

        self._feedback_label = ctk.CTkLabel(
            footer,
            text="※ 右上の「×」ボタンでインジケーター（タスクトレイ）に常駐格納します",
            font=self._font_small,
            text_color=("gray35", "gray70"),
            anchor="w",
        )
        self._feedback_label.grid(row=0, column=0, columnspan=3, pady=(0, 8), sticky="ew")

        self._save_btn = ctk.CTkButton(
            footer,
            text="設定を保存して適用",
            command=self._on_save_clicked,
            font=self._font_body,
            height=36,
        )
        self._save_btn.grid(row=1, column=0, padx=(0, 8), sticky="ew")

        ctk.CTkButton(
            footer,
            text="トレイに隠す",
            command=self.hide_to_tray,
            fg_color=("gray75", "gray30"),
            hover_color=("gray65", "gray40"),
            text_color=("gray10", "gray95"),
            font=self._font_body,
            width=120,
            height=36,
        ).grid(row=1, column=1, padx=(0, 8))

        ctk.CTkButton(
            footer,
            text="アプリ終了",
            command=self.quit_app,
            fg_color=("#DC2626", "#991B1B"),
            hover_color=("#B91C1C", "#7F1D1D"),
            font=self._font_body,
            width=100,
            height=36,
        ).grid(row=1, column=2)

    def _build_day_holiday_card(self, parent: ctk.CTkScrollableFrame, row: int) -> None:
        """曜日・祝日（平日のみONなど）の設定カードを構築する。"""
        card = ctk.CTkFrame(parent, corner_radius=12)
        card.grid(row=row, column=0, padx=6, pady=(4, 10), sticky="ew")
        card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            card,
            text="曜日・祝日ルール（平日のみONなど）",
            font=self._font_section,
        ).grid(row=0, column=0, padx=16, pady=(12, 4), sticky="w")

        ctk.CTkLabel(
            card,
            text="プリセットを選ぶだけで「平日のみ画面ロック防止ON（土日祝OFF）」を簡単に設定できます。",
            font=self._font_small,
            text_color=("gray35", "gray70"),
            wraplength=500,
            justify="left",
        ).grid(row=1, column=0, padx=16, pady=(0, 8), sticky="w")

        self._preset_var = ctk.StringVar(value=_PRESET_TO_LABEL[self._config.day_preset])
        self._preset_seg = ctk.CTkSegmentedButton(
            card,
            values=list(_PRESET_TO_LABEL.values()),
            variable=self._preset_var,
            command=self._on_preset_selected,
            font=self._font_small,
        )
        self._preset_seg.grid(row=2, column=0, padx=16, pady=(0, 12), sticky="ew")

        # 曜日個別チェックボックス
        weekday_frame = ctk.CTkFrame(card, fg_color="transparent")
        weekday_frame.grid(row=3, column=0, padx=16, pady=(0, 10), sticky="ew")

        ctk.CTkLabel(weekday_frame, text="有効にする曜日:", font=self._font_body).pack(
            side="left", padx=(0, 10)
        )

        self._weekday_vars: list[ctk.BooleanVar] = []
        for idx, label in enumerate(WEEKDAY_LABELS_JA):
            var = ctk.BooleanVar(value=True)
            self._weekday_vars.append(var)
            cb = ctk.CTkCheckBox(
                weekday_frame,
                text=label,
                variable=var,
                width=42,
                checkbox_width=18,
                checkbox_height=18,
                font=self._font_body,
                command=self._on_weekday_or_holiday_edited,
            )
            cb.pack(side="left", padx=2)

        # 祝日ルール選択
        holiday_row = ctk.CTkFrame(card, fg_color="transparent")
        holiday_row.grid(row=4, column=0, padx=16, pady=(0, 14), sticky="ew")
        holiday_row.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(holiday_row, text="日本の祝日の扱い:", font=self._font_body).grid(
            row=0, column=0, padx=(0, 10), sticky="w"
        )
        self._holiday_var = ctk.StringVar(value=_HOLIDAY_TO_LABEL[self._config.holiday_behavior])
        self._holiday_seg = ctk.CTkSegmentedButton(
            holiday_row,
            values=list(_HOLIDAY_TO_LABEL.values()),
            variable=self._holiday_var,
            command=self._on_holiday_selected,
            font=self._font_small,
        )
        self._holiday_seg.grid(row=0, column=1, sticky="ew")

    def _build_period_time_card(self, parent: ctk.CTkScrollableFrame, row: int) -> None:
        """期間および時間帯の設定カードを構築する。"""
        card = ctk.CTkFrame(parent, corner_radius=12)
        card.grid(row=row, column=0, padx=6, pady=(0, 10), sticky="ew")
        card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            card,
            text="期間・時間帯スケジュール",
            font=self._font_section,
        ).grid(row=0, column=0, padx=16, pady=(12, 8), sticky="w")

        # --- 有効期間 ---
        self._use_date_range_var = ctk.BooleanVar(value=self._config.use_date_range)
        self._date_range_switch = ctk.CTkSwitch(
            card,
            text="期間を指定して有効化する（YYYY-MM-DD）",
            variable=self._use_date_range_var,
            command=self._refresh_period_time_inputs_state,
            font=self._font_body,
        )
        self._date_range_switch.grid(row=1, column=0, padx=16, pady=(0, 6), sticky="w")

        date_row = ctk.CTkFrame(card, fg_color="transparent")
        date_row.grid(row=2, column=0, padx=16, pady=(0, 6), sticky="ew")

        self._start_date_entry = ctk.CTkEntry(
            date_row, width=125, placeholder_text="開始日 (空欄=制限なし)", font=self._font_body
        )
        self._start_date_entry.pack(side="left")

        ctk.CTkLabel(date_row, text=" 〜 ", font=self._font_body).pack(side="left", padx=4)

        self._end_date_entry = ctk.CTkEntry(
            date_row, width=125, placeholder_text="終了日 (空欄=制限なし)", font=self._font_body
        )
        self._end_date_entry.pack(side="left")

        self._btn_today = ctk.CTkButton(
            date_row, text="今日〜", width=62, height=28, font=self._font_small,
            command=self._fill_start_today,
        )
        self._btn_today.pack(side="left", padx=(10, 4))

        self._btn_month_end = ctk.CTkButton(
            date_row, text="今月末まで", width=78, height=28, font=self._font_small,
            command=self._fill_end_of_month,
        )
        self._btn_month_end.pack(side="left", padx=(0, 4))

        self._btn_clear_dates = ctk.CTkButton(
            date_row, text="クリア", width=54, height=28, font=self._font_small,
            fg_color=("gray75", "gray30"), text_color=("gray10", "gray95"),
            command=self._clear_date_inputs,
        )
        self._btn_clear_dates.pack(side="left")

        # 区切り線
        ctk.CTkFrame(card, height=1, fg_color=("gray80", "gray30")).grid(
            row=3, column=0, padx=16, pady=10, sticky="ew"
        )

        # --- 時間帯 ---
        self._use_time_range_var = ctk.BooleanVar(value=self._config.use_time_range)
        self._time_range_switch = ctk.CTkSwitch(
            card,
            text="時間帯を指定して有効化する（OFF の場合は終日）",
            variable=self._use_time_range_var,
            command=self._refresh_period_time_inputs_state,
            font=self._font_body,
        )
        self._time_range_switch.grid(row=4, column=0, padx=16, pady=(0, 6), sticky="w")

        time_row = ctk.CTkFrame(card, fg_color="transparent")
        time_row.grid(row=5, column=0, padx=16, pady=(0, 4), sticky="ew")

        time_choices = _build_time_choices()
        self._start_time_combo = ctk.CTkComboBox(
            time_row, values=time_choices, width=105, font=self._font_body
        )
        self._start_time_combo.pack(side="left")

        ctk.CTkLabel(time_row, text=" 〜 ", font=self._font_body).pack(side="left", padx=4)

        self._end_time_combo = ctk.CTkComboBox(
            time_row, values=time_choices, width=105, font=self._font_body
        )
        self._end_time_combo.pack(side="left")

        self._btn_preset_9_18 = ctk.CTkButton(
            time_row, text="09:00-18:00", width=92, height=28, font=self._font_small,
            command=lambda: self._apply_time_preset("09:00", "18:00"),
        )
        self._btn_preset_9_18.pack(side="left", padx=(10, 4))

        self._btn_preset_9_1730 = ctk.CTkButton(
            time_row, text="09:00-17:30", width=92, height=28, font=self._font_small,
            command=lambda: self._apply_time_preset("09:00", "17:30"),
        )
        self._btn_preset_9_1730.pack(side="left")

        ctk.CTkLabel(
            card,
            text="※ HH:MM 形式で手入力も可能です（22:00〜06:00 のような日跨ぎ指定にも対応）。",
            font=self._font_small,
            text_color=("gray35", "gray70"),
        ).grid(row=6, column=0, padx=16, pady=(2, 12), sticky="w")

    def _build_options_card(self, parent: ctk.CTkScrollableFrame, row: int) -> None:
        """防止方式および常駐設定カードを構築する。"""
        card = ctk.CTkFrame(parent, corner_radius=12)
        card.grid(row=row, column=0, padx=6, pady=(0, 8), sticky="ew")
        card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            card,
            text="防止方式・常駐設定",
            font=self._font_section,
        ).grid(row=0, column=0, columnspan=2, padx=16, pady=(12, 8), sticky="w")

        ctk.CTkLabel(card, text="画面ロック防止方式:", font=self._font_body).grid(
            row=1, column=0, padx=(16, 10), pady=4, sticky="w"
        )
        self._method_var = ctk.StringVar(value=_METHOD_TO_LABEL[self._config.keep_method])
        ctk.CTkOptionMenu(
            card,
            values=list(_METHOD_TO_LABEL.values()),
            variable=self._method_var,
            font=self._font_body,
        ).grid(row=1, column=1, padx=(0, 16), pady=4, sticky="ew")

        ctk.CTkLabel(card, text="外観テーマ:", font=self._font_body).grid(
            row=2, column=0, padx=(16, 10), pady=4, sticky="w"
        )
        self._appearance_var = ctk.StringVar(
            value=_APPEARANCE_TO_LABEL.get(self._config.appearance_mode, "システムに合わせる")
        )
        ctk.CTkOptionMenu(
            card,
            values=list(_APPEARANCE_TO_LABEL.values()),
            variable=self._appearance_var,
            command=self._on_appearance_changed,
            font=self._font_body,
        ).grid(row=2, column=1, padx=(0, 16), pady=4, sticky="ew")

        self._start_minimized_var = ctk.BooleanVar(value=self._config.start_minimized)
        ctk.CTkCheckBox(
            card,
            text="アプリ起動時はトレイに格納した状態で開始する",
            variable=self._start_minimized_var,
            font=self._font_body,
        ).grid(row=3, column=0, columnspan=2, padx=16, pady=(8, 4), sticky="w")

        self._startup_var = ctk.BooleanVar(value=is_startup_enabled())
        ctk.CTkCheckBox(
            card,
            text="Windows 起動時に自動起動する（スタートアップ登録）",
            variable=self._startup_var,
            command=self._on_startup_toggled,
            font=self._font_body,
        ).grid(row=4, column=0, columnspan=2, padx=16, pady=(4, 14), sticky="w")

    def _load_config_into_form(self, cfg: AppConfig) -> None:
        """AppConfig の値を各フォームウィジェットへ反映する。"""
        self._suppress_form_events = True
        try:
            self._master_mode_var.set(_MASTER_MODE_TO_LABEL[cfg.master_mode])
            self._preset_var.set(_PRESET_TO_LABEL[cfg.day_preset])
            for idx, var in enumerate(self._weekday_vars):
                var.set(cfg.weekdays_enabled[idx])
            self._holiday_var.set(_HOLIDAY_TO_LABEL[cfg.holiday_behavior])

            self._use_date_range_var.set(cfg.use_date_range)
            self._start_date_entry.delete(0, "end")
            self._start_date_entry.insert(0, cfg.start_date)
            self._end_date_entry.delete(0, "end")
            self._end_date_entry.insert(0, cfg.end_date)

            self._use_time_range_var.set(cfg.use_time_range)
            self._start_time_combo.set(cfg.start_time)
            self._end_time_combo.set(cfg.end_time)

            self._method_var.set(_METHOD_TO_LABEL[cfg.keep_method])
            self._appearance_var.set(
                _APPEARANCE_TO_LABEL.get(cfg.appearance_mode, "システムに合わせる")
            )
            self._start_minimized_var.set(cfg.start_minimized)
        finally:
            self._suppress_form_events = False

        self._refresh_period_time_inputs_state()

    def _collect_config_from_form(self) -> AppConfig:
        """フォーム上の現在の入力値を新しい AppConfig として収集する。"""
        master_mode = _LABEL_TO_MASTER_MODE.get(self._master_mode_var.get(), "auto")
        weekdays = [var.get() for var in self._weekday_vars]
        holiday_behavior = _LABEL_TO_HOLIDAY.get(self._holiday_var.get(), "exclude")
        keep_method = _LABEL_TO_METHOD.get(self._method_var.get(), "standard")
        appearance_mode = _LABEL_TO_APPEARANCE.get(self._appearance_var.get(), "System")

        candidate = AppConfig(
            master_mode=master_mode,
            day_preset=_LABEL_TO_PRESET.get(self._preset_var.get(), "custom"),
            weekdays_enabled=weekdays,
            holiday_behavior=holiday_behavior,
            use_date_range=self._use_date_range_var.get(),
            start_date=self._start_date_entry.get().strip(),
            end_date=self._end_date_entry.get().strip(),
            use_time_range=self._use_time_range_var.get(),
            start_time=self._start_time_combo.get().strip(),
            end_time=self._end_time_combo.get().strip(),
            keep_method=keep_method,
            interval_seconds=self._config.interval_seconds,
            start_minimized=self._start_minimized_var.get(),
            appearance_mode=appearance_mode,
        )
        candidate.day_preset = candidate.infer_day_preset()
        return candidate

    def _refresh_period_time_inputs_state(self) -> None:
        """期間・時間帯スイッチのON/OFFに合わせて入力欄の有効状態を切り替える。"""
        date_state = "normal" if self._use_date_range_var.get() else "disabled"
        for widget in (
            self._start_date_entry,
            self._end_date_entry,
            self._btn_today,
            self._btn_month_end,
            self._btn_clear_dates,
        ):
            widget.configure(state=date_state)

        time_state = "normal" if self._use_time_range_var.get() else "disabled"
        for widget in (
            self._start_time_combo,
            self._end_time_combo,
            self._btn_preset_9_18,
            self._btn_preset_9_1730,
        ):
            widget.configure(state=time_state)

    # === イベントハンドラ ===

    def _on_master_mode_changed(self, selected_label: str) -> None:
        if self._suppress_form_events:
            return
        mode = _LABEL_TO_MASTER_MODE.get(selected_label, "auto")
        self._apply_master_mode(mode)

    def _apply_master_mode(self, mode: MasterMode) -> None:
        """マスター動作モードを即座に適用・保存する。"""
        self._config.master_mode = mode
        self._suppress_form_events = True
        try:
            self._master_mode_var.set(_MASTER_MODE_TO_LABEL[mode])
        finally:
            self._suppress_form_events = False
        save_config(self._config)
        self._evaluate_and_apply()
        self._set_feedback(f"動作モードを「{_MASTER_MODE_TO_LABEL[mode]}」に切り替えました。", is_error=False)

    def _on_preset_selected(self, selected_label: str) -> None:
        if self._suppress_form_events:
            return
        preset = _LABEL_TO_PRESET.get(selected_label, "custom")
        if preset == "custom":
            return
        temp = AppConfig()
        temp.apply_day_preset(preset)
        self._suppress_form_events = True
        try:
            for idx, var in enumerate(self._weekday_vars):
                var.set(temp.weekdays_enabled[idx])
            self._holiday_var.set(_HOLIDAY_TO_LABEL[temp.holiday_behavior])
        finally:
            self._suppress_form_events = False
        self._set_feedback("「設定を保存して適用」を押すと変更が反映されます。", is_error=False)

    def _on_holiday_selected(self, _selected_label: str) -> None:
        self._on_weekday_or_holiday_edited()

    def _on_weekday_or_holiday_edited(self) -> None:
        """曜日または祝日設定の手動編集時にプリセット表示を自動同期する。"""
        if self._suppress_form_events:
            return
        temp = AppConfig(
            weekdays_enabled=[v.get() for v in self._weekday_vars],
            holiday_behavior=_LABEL_TO_HOLIDAY.get(self._holiday_var.get(), "exclude"),
        )
        inferred = temp.infer_day_preset()
        self._suppress_form_events = True
        try:
            self._preset_var.set(_PRESET_TO_LABEL[inferred])
        finally:
            self._suppress_form_events = False
        self._set_feedback("「設定を保存して適用」を押すと変更が反映されます。", is_error=False)

    def _fill_start_today(self) -> None:
        self._start_date_entry.delete(0, "end")
        self._start_date_entry.insert(0, date.today().isoformat())

    def _fill_end_of_month(self) -> None:
        today = date.today()
        last_day = calendar.monthrange(today.year, today.month)[1]
        self._end_date_entry.delete(0, "end")
        self._end_date_entry.insert(0, date(today.year, today.month, last_day).isoformat())

    def _clear_date_inputs(self) -> None:
        self._start_date_entry.delete(0, "end")
        self._end_date_entry.delete(0, "end")

    def _apply_time_preset(self, start: str, end: str) -> None:
        self._start_time_combo.set(start)
        self._end_time_combo.set(end)

    def _on_appearance_changed(self, selected_label: str) -> None:
        mode = _LABEL_TO_APPEARANCE.get(selected_label, "System")
        ctk.set_appearance_mode(mode)

    def _on_startup_toggled(self) -> None:
        desired = self._startup_var.get()
        ok, msg = set_startup_enabled(desired)
        if not ok:
            self._startup_var.set(not desired)
            self._set_feedback(msg, is_error=True)
            messagebox.showerror("スタートアップ設定エラー", msg, parent=self)
        else:
            self._set_feedback(msg, is_error=False)

    def _on_save_clicked(self) -> None:
        candidate = self._collect_config_from_form()
        errors = candidate.validate()
        if errors:
            error_text = "\n".join(f"・{err}" for err in errors)
            self._set_feedback(errors[0], is_error=True)
            messagebox.showwarning("入力内容の確認", error_text, parent=self)
            return

        self._config = candidate
        save_config(self._config)
        self._load_config_into_form(self._config)
        self._evaluate_and_apply()
        self._set_feedback("設定を保存し、即座に反映しました。", is_error=False)

    def _set_feedback(self, message: str, is_error: bool) -> None:
        color = ("#DC2626", "#F87171") if is_error else ("#059669", "#34D399")
        self._feedback_label.configure(text=message, text_color=color)

    # === 定期評価・トレイ連携 ===

    def _start_tray(self) -> None:
        self._tray = SystemTrayController(
            on_open_window=lambda: self.after(0, self.show_from_tray),
            on_change_mode=lambda mode: self.after(0, lambda: self._apply_master_mode(mode)),
            on_exit=lambda: self.after(0, self.quit_app),
            get_current_mode=lambda: self._config.master_mode,
            get_status_text=lambda: (
                self._last_evaluation.status_label if self._last_evaluation else "起動中"
            ),
        )
        self._tray.start()

    def _evaluate_and_apply(self) -> None:
        """現在時刻・設定に基づいてロック防止状態を評価し、UI・エンジン・トレイへ反映する。"""
        evaluation = evaluate_schedule(self._config)
        self._last_evaluation = evaluation

        self._keeper.update(
            should_keep_awake=evaluation.should_keep_awake,
            method=self._config.keep_method,
            interval_seconds=self._config.interval_seconds,
        )

        # UI ステータス更新
        self._today_label.configure(text=f"今日: {evaluation.day_summary}")
        self._status_title_label.configure(text=evaluation.status_label)
        self._status_reason_label.configure(text=evaluation.reason)

        if self._config.master_mode == "off":
            dot_color = ("#64748B", "#94A3B8")
            tray_state: TrayState = "off"
        elif evaluation.should_keep_awake:
            dot_color = ("#059669", "#10B981")
            tray_state = "active"
        else:
            dot_color = ("#2563EB", "#60A5FA")
            tray_state = "standby"

        self._status_dot.configure(text_color=dot_color)

        if self._tray is not None:
            tooltip = f"{__app_name__} - {evaluation.status_label}\n{evaluation.reason}"
            self._tray.update_status(tray_state, tooltip)

    def _tick(self) -> None:
        """定期監視ループ（5秒間隔でスケジュールと時刻変化をチェック）。"""
        if self._is_quitting:
            return
        self._evaluate_and_apply()
        self.after(5000, self._tick)

    def hide_to_tray(self) -> None:
        """ウィンドウを非表示にし、タスクトレイ常駐のみにする。"""
        self.withdraw()

    def show_from_tray(self) -> None:
        """タスクトレイからウィンドウを再表示して前面に出す。"""
        self.deiconify()
        self.state("normal")
        self.lift()
        self.focus_force()

    def quit_app(self) -> None:
        """ロック防止を解除してアプリケーションを完全に終了する。"""
        if self._is_quitting:
            return
        self._is_quitting = True
        try:
            self._keeper.release()
        except Exception:
            pass
        if self._tray is not None:
            self._tray.stop()
        self.destroy()
