"""設定管理モジュールのユニットテスト。"""

import tempfile
import unittest
from pathlib import Path

from deskawake.config import AppConfig, load_config, save_config


class TestConfig(unittest.TestCase):
    """AppConfig のプリセット・バリデーション・永続化を検証するテストケース。"""

    def test_default_config_is_weekdays_only(self) -> None:
        """初期状態は平日のみON（土日祝OFF）かつ正常にバリデーションを通ること。"""
        cfg = AppConfig()
        self.assertEqual(cfg.day_preset, "weekdays_only")
        self.assertEqual(cfg.weekdays_enabled, [True, True, True, True, True, False, False])
        self.assertEqual(cfg.holiday_behavior, "exclude")
        self.assertEqual(cfg.validate(), [])

    def test_presets_and_infer(self) -> None:
        """プリセット適用と逆推定が一致すること。"""
        cfg = AppConfig()
        cfg.apply_day_preset("everyday")
        self.assertEqual(cfg.weekdays_enabled, [True] * 7)
        self.assertEqual(cfg.infer_day_preset(), "everyday")

        cfg.apply_day_preset("weekends_holidays_only")
        self.assertEqual(cfg.weekdays_enabled, [False, False, False, False, False, True, True])
        self.assertEqual(cfg.holiday_behavior, "always_on")
        self.assertEqual(cfg.infer_day_preset(), "weekends_holidays_only")

        cfg.weekdays_enabled[0] = True
        self.assertEqual(cfg.infer_day_preset(), "custom")

    def test_validation_errors(self) -> None:
        """不正な日付・逆転期間・不正な時刻がエラーとして検出されること。"""
        cfg = AppConfig(
            use_date_range=True,
            start_date="2026-12-20",
            end_date="2026-12-10",
            use_time_range=True,
            start_time="25:00",
            end_time="abc",
        )
        errors = cfg.validate()
        self.assertEqual(len(errors), 3)

    def test_save_and_load_roundtrip(self) -> None:
        """設定のJSON保存と読み込みで内容が忠実に復元されること。"""
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "config.json"
            original = AppConfig(
                master_mode="always_on",
                use_date_range=True,
                start_date="2026-12-01",
                end_date="2026-12-31",
                start_time="08:30",
                end_time="19:15",
                keep_method="f15_key",
                start_minimized=True,
            )
            save_config(original, path)
            loaded = load_config(path)
            self.assertEqual(loaded, original)

    def test_load_corrupted_json_returns_default(self) -> None:
        """破損したJSONファイルを読み込んでも例外を出さずデフォルト設定を返すこと。"""
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "config.json"
            path.write_text("{broken json", encoding="utf-8")
            loaded = load_config(path)
            self.assertEqual(loaded, AppConfig())


if __name__ == "__main__":
    unittest.main()
