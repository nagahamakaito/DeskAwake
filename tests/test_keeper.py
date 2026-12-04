"""画面ロック防止エンジンおよびトレイアイコン生成のユニットテスト。"""

import unittest

from deskawake.keeper import (
    ES_CONTINUOUS,
    ES_DISPLAY_REQUIRED,
    ES_SYSTEM_REQUIRED,
    AwakeKeeper,
)
from deskawake.tray import create_tray_icon_image


class _FakeBackend:
    """テスト用の疑似 OS バックエンド。"""

    def __init__(self) -> None:
        self.execution_flags: list[int] = []
        self.f15_count = 0
        self.jiggle_count = 0

    def set_execution_state(self, flags: int) -> bool:
        self.execution_flags.append(flags)
        return True

    def send_f15_key(self) -> bool:
        self.f15_count += 1
        return True

    def jiggle_mouse(self) -> bool:
        self.jiggle_count += 1
        return True


class TestKeeperAndTray(unittest.TestCase):
    """AwakeKeeper の状態遷移・更新間隔・トレイアイコン生成を検証するテストケース。"""

    def test_keeper_activation_interval_and_release(self) -> None:
        """有効化・インターバル経過後の再送・無効化時の解除が正しく動くこと。"""
        now = [100.0]
        backend = _FakeBackend()
        keeper = AwakeKeeper(backend=backend, clock=lambda: now[0])

        expected_active_flag = ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED

        # 初回有効化
        keeper.update(True, "f15_key", interval_seconds=30)
        self.assertTrue(keeper.is_active)
        self.assertEqual(backend.execution_flags, [expected_active_flag])
        self.assertEqual(backend.f15_count, 1)

        # 10秒経過では再送信されない
        now[0] = 110.0
        keeper.update(True, "f15_key", interval_seconds=30)
        self.assertEqual(len(backend.execution_flags), 1)
        self.assertEqual(backend.f15_count, 1)

        # 30秒経過で再送信される
        now[0] = 131.0
        keeper.update(True, "f15_key", interval_seconds=30)
        self.assertEqual(len(backend.execution_flags), 2)
        self.assertEqual(backend.f15_count, 2)

        # スケジュール外になったら解除フラグを送る
        keeper.update(False, "f15_key", interval_seconds=30)
        self.assertFalse(keeper.is_active)
        self.assertEqual(backend.execution_flags[-1], ES_CONTINUOUS)

    def test_mouse_jiggle_method(self) -> None:
        """mouse_jiggle 方式が選択された場合にマウス微動が呼ばれること。"""
        backend = _FakeBackend()
        keeper = AwakeKeeper(backend=backend, clock=lambda: 0.0)
        keeper.update(True, "mouse_jiggle", interval_seconds=30)
        self.assertEqual(backend.jiggle_count, 1)
        self.assertEqual(backend.f15_count, 0)

    def test_tray_icon_generation(self) -> None:
        """各状態向けのトレイアイコン画像が期待サイズで生成され、互いに異なること。"""
        img_active = create_tray_icon_image("active", size=64)
        img_standby = create_tray_icon_image("standby", size=64)
        img_off = create_tray_icon_image("off", size=64)

        self.assertEqual(img_active.size, (64, 64))
        self.assertEqual(img_standby.size, (64, 64))
        self.assertEqual(img_off.size, (64, 64))
        self.assertNotEqual(img_active.tobytes(), img_standby.tobytes())
        self.assertNotEqual(img_standby.tobytes(), img_off.tobytes())


if __name__ == "__main__":
    unittest.main()
