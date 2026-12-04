"""システムトレイ（インジケーター）常駐アイコンとメニューを管理するモジュール。"""

from __future__ import annotations

from typing import Callable, Literal

import pystray
from PIL import Image, ImageDraw

from deskawake.config import MasterMode

TrayState = Literal["active", "standby", "off"]


def create_tray_icon_image(state: TrayState, size: int = 64) -> Image.Image:
    """状態に応じた視認性の高いシステムトレイ用アイコン画像を生成する。"""
    # アンチエイリアス効果のため 2 倍解像度で描画してから縮小する
    scale = 2
    canvas_size = size * scale
    img = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    if state == "active":
        bg_color = (16, 185, 129, 255)      # エメラルドグリーン（稼働中）
        border_color = (5, 150, 105, 255)
        inner_color = (255, 255, 255, 255)
    elif state == "standby":
        bg_color = (59, 130, 246, 255)      # ブルー（スケジュール待機中）
        border_color = (37, 99, 235, 255)
        inner_color = (255, 255, 255, 255)
    else:
        bg_color = (100, 116, 139, 255)     # スレートグレー（停止中）
        border_color = (71, 85, 105, 255)
        inner_color = (226, 232, 240, 255)

    pad = 8
    # 背景の丸型バッジ
    draw.ellipse(
        (pad, pad, canvas_size - pad, canvas_size - pad),
        fill=bg_color,
        outline=border_color,
        width=6,
    )

    cx = canvas_size // 2
    cy = canvas_size // 2

    if state == "active":
        # 中心の明るい瞳／太陽モチーフ（画面点灯をイメージ）
        r_outer = 26
        r_inner = 12
        draw.ellipse((cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer), outline=inner_color, width=8)
        draw.ellipse((cx - r_inner, cy - r_inner, cx + r_inner, cy + r_inner), fill=inner_color)
    elif state == "standby":
        # 時計の針モチーフ（スケジュール待機中）
        r_clock = 28
        draw.ellipse((cx - r_clock, cy - r_clock, cx + r_clock, cy + r_clock), outline=inner_color, width=7)
        draw.line((cx, cy, cx, cy - 17), fill=inner_color, width=7)
        draw.line((cx, cy, cx + 14, cy + 6), fill=inner_color, width=7)
    else:
        # 一時停止アイコン（二本線）
        bar_w = 10
        bar_h = 36
        gap = 10
        draw.rounded_rectangle(
            (cx - gap - bar_w, cy - bar_h // 2, cx - gap, cy + bar_h // 2),
            radius=3,
            fill=inner_color,
        )
        draw.rounded_rectangle(
            (cx + gap, cy - bar_h // 2, cx + gap + bar_w, cy + bar_h // 2),
            radius=3,
            fill=inner_color,
        )

    return img.resize((size, size), Image.Resampling.LANCZOS)


class SystemTrayController:
    """pystray をラップし、UIスレッドと安全に連携するシステムトレイ管理クラス。"""

    def __init__(
        self,
        on_open_window: Callable[[], None],
        on_change_mode: Callable[[MasterMode], None],
        on_exit: Callable[[], None],
        get_current_mode: Callable[[], MasterMode],
        get_status_text: Callable[[], str],
    ) -> None:
        self._on_open_window = on_open_window
        self._on_change_mode = on_change_mode
        self._on_exit = on_exit
        self._get_current_mode = get_current_mode
        self._get_status_text = get_status_text

        self._current_state: TrayState = "standby"
        self._icons = {
            "active": create_tray_icon_image("active"),
            "standby": create_tray_icon_image("standby"),
            "off": create_tray_icon_image("off"),
        }
        self._tray_icon: pystray.Icon | None = None

    def start(self) -> None:
        """システムトレイアイコンを非同期（バックグラウンドスレッド）で開始する。"""
        menu = pystray.Menu(
            pystray.MenuItem(
                lambda item: f"状態: {self._get_status_text()}",
                None,
                enabled=False,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "設定画面を開く",
                self._handle_open,
                default=True,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "スケジュール通り（自動）",
                lambda icon, item: self._on_change_mode("auto"),
                checked=lambda item: self._get_current_mode() == "auto",
                radio=True,
            ),
            pystray.MenuItem(
                "強制ON（常にロック防止）",
                lambda icon, item: self._on_change_mode("always_on"),
                checked=lambda item: self._get_current_mode() == "always_on",
                radio=True,
            ),
            pystray.MenuItem(
                "停止（一時OFF）",
                lambda icon, item: self._on_change_mode("off"),
                checked=lambda item: self._get_current_mode() == "off",
                radio=True,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("終了", self._handle_exit),
        )

        self._tray_icon = pystray.Icon(
            name="DeskAwake",
            icon=self._icons[self._current_state],
            title="DeskAwake - 起動中",
            menu=menu,
        )
        self._tray_icon.run_detached()

    def update_status(self, state: TrayState, tooltip: str) -> None:
        """トレイアイコン画像・ツールチップ・メニュー表示を更新する。"""
        if self._tray_icon is None:
            return
        if state != self._current_state:
            self._current_state = state
            self._tray_icon.icon = self._icons[state]
        # Windows のトレイツールチップは最大 127 文字制限があるため安全に切り詰める
        self._tray_icon.title = tooltip[:120]
        try:
            self._tray_icon.update_menu()
        except Exception:
            pass

    def stop(self) -> None:
        """システムトレイアイコンを停止・破棄する。"""
        if self._tray_icon is not None:
            try:
                self._tray_icon.stop()
            except Exception:
                pass
            self._tray_icon = None

    def _handle_open(self, icon, item) -> None:
        self._on_open_window()

    def _handle_exit(self, icon, item) -> None:
        self._on_exit()
