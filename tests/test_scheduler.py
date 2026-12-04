"""スケジュール判定モジュールのユニットテスト。"""

import unittest
from datetime import datetime

from deskawake.config import AppConfig
from deskawake.scheduler import evaluate_schedule


class TestScheduler(unittest.TestCase):
    """期間・時間帯・平日・土日祝の判定ロジックを検証するテストケース。"""

    def test_weekdays_only_mode(self) -> None:
        """平日のみON設定で、平日稼働・土日停止・祝日停止となること。"""
        cfg = AppConfig(
            master_mode="auto",
            use_time_range=True,
            start_time="09:00",
            end_time="18:00",
        )
        cfg.apply_day_preset("weekdays_only")

        # 2026-12-04 (金) 10:00 -> 平日・時間内なのでON
        res_weekday = evaluate_schedule(cfg, datetime(2026, 12, 4, 10, 0))
        self.assertTrue(res_weekday.should_keep_awake)

        # 2026-12-05 (土) 10:00 -> 土曜なのでOFF
        res_sat = evaluate_schedule(cfg, datetime(2026, 12, 5, 10, 0))
        self.assertFalse(res_sat.should_keep_awake)

        # 2026-12-06 (日) 10:00 -> 日曜なのでOFF
        res_sun = evaluate_schedule(cfg, datetime(2026, 12, 6, 10, 0))
        self.assertFalse(res_sun.should_keep_awake)

        # 2026-11-23 (月) 10:00 -> 勤労感謝の日（祝日）なのでOFF
        res_holiday = evaluate_schedule(cfg, datetime(2026, 11, 23, 10, 0))
        self.assertFalse(res_holiday.should_keep_awake)
        self.assertIn("勤労感謝の日", res_holiday.reason)

        # 2026-09-22 (火) 10:00 -> 国民の休日なのでOFF
        res_citizens = evaluate_schedule(cfg, datetime(2026, 9, 22, 10, 0))
        self.assertFalse(res_citizens.should_keep_awake)

    def test_weekends_holidays_only_mode(self) -> None:
        """土日祝のみON設定で、平日OFF・土日祝ONとなること。"""
        cfg = AppConfig(use_time_range=False)
        cfg.apply_day_preset("weekends_holidays_only")

        self.assertFalse(evaluate_schedule(cfg, datetime(2026, 12, 4, 12, 0)).should_keep_awake)
        self.assertTrue(evaluate_schedule(cfg, datetime(2026, 12, 5, 12, 0)).should_keep_awake)
        self.assertTrue(evaluate_schedule(cfg, datetime(2026, 11, 23, 12, 0)).should_keep_awake)

    def test_date_range_filtering(self) -> None:
        """有効期間の前後でOFF、期間内でONになること。"""
        cfg = AppConfig(
            use_date_range=True,
            start_date="2026-12-02",
            end_date="2026-12-04",
            use_time_range=False,
        )
        cfg.apply_day_preset("everyday")

        self.assertFalse(evaluate_schedule(cfg, datetime(2026, 12, 1, 12, 0)).should_keep_awake)
        self.assertTrue(evaluate_schedule(cfg, datetime(2026, 12, 2, 0, 0)).should_keep_awake)
        self.assertTrue(evaluate_schedule(cfg, datetime(2026, 12, 4, 23, 59)).should_keep_awake)
        self.assertFalse(evaluate_schedule(cfg, datetime(2026, 12, 5, 0, 0)).should_keep_awake)

    def test_time_range_boundaries(self) -> None:
        """開始時刻ちょうどはON、終了時刻ちょうどはOFFになること。"""
        cfg = AppConfig(
            use_time_range=True,
            start_time="09:00",
            end_time="18:00",
        )
        cfg.apply_day_preset("everyday")

        self.assertFalse(evaluate_schedule(cfg, datetime(2026, 12, 4, 8, 59)).should_keep_awake)
        self.assertTrue(evaluate_schedule(cfg, datetime(2026, 12, 4, 9, 0)).should_keep_awake)
        self.assertTrue(evaluate_schedule(cfg, datetime(2026, 12, 4, 17, 59)).should_keep_awake)
        self.assertFalse(evaluate_schedule(cfg, datetime(2026, 12, 4, 18, 0)).should_keep_awake)

    def test_overnight_time_range_with_weekday_rule(self) -> None:
        """日跨ぎ時間帯（22:00〜06:00）が前日基準で平日・土日を正しく判定すること。"""
        cfg = AppConfig(
            use_time_range=True,
            start_time="22:00",
            end_time="06:00",
        )
        cfg.apply_day_preset("weekdays_only")

        # 金曜 23:00 -> 金曜枠なのでON
        self.assertTrue(evaluate_schedule(cfg, datetime(2026, 12, 4, 23, 0)).should_keep_awake)
        # 土曜 03:00 -> 金曜夜からの継続枠なのでON
        self.assertTrue(evaluate_schedule(cfg, datetime(2026, 12, 5, 3, 0)).should_keep_awake)
        # 日曜 03:00 -> 土曜夜からの枠（土曜は対象外）なのでOFF
        self.assertFalse(evaluate_schedule(cfg, datetime(2026, 12, 6, 3, 0)).should_keep_awake)
        # 金曜 12:00 -> 時間帯外なのでOFF
        self.assertFalse(evaluate_schedule(cfg, datetime(2026, 12, 4, 12, 0)).should_keep_awake)

    def test_master_modes_override_schedule(self) -> None:
        """強制ONと停止モードがスケジュールより優先されること。"""
        cfg = AppConfig(master_mode="always_on")
        # 日曜深夜でも強制ONなら稼働
        self.assertTrue(evaluate_schedule(cfg, datetime(2026, 12, 6, 2, 0)).should_keep_awake)

        cfg.master_mode = "off"
        # 平日昼でも停止ならOFF
        self.assertFalse(evaluate_schedule(cfg, datetime(2026, 12, 4, 12, 0)).should_keep_awake)


if __name__ == "__main__":
    unittest.main()
