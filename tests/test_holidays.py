"""日本の祝日判定モジュールのユニットテスト。"""

import unittest
from datetime import date

from deskawake.holidays import get_holiday_name, is_japanese_holiday


class TestJapaneseHolidays(unittest.TestCase):
    """日本の祝日・振替休日・国民の休日の判定を検証するテストケース。"""

    def test_fixed_and_happy_monday_holidays_2026(self) -> None:
        """2026年の固定祝日・ハッピーマンデー・春分/秋分の日を正しく判定できること。"""
        self.assertEqual(get_holiday_name(date(2026, 1, 1)), "元日")
        self.assertEqual(get_holiday_name(date(2026, 1, 12)), "成人の日")
        self.assertEqual(get_holiday_name(date(2026, 2, 11)), "建国記念の日")
        self.assertEqual(get_holiday_name(date(2026, 2, 23)), "天皇誕生日")
        self.assertEqual(get_holiday_name(date(2026, 3, 20)), "春分の日")
        self.assertEqual(get_holiday_name(date(2026, 4, 29)), "昭和の日")
        self.assertEqual(get_holiday_name(date(2026, 7, 20)), "海の日")
        self.assertEqual(get_holiday_name(date(2026, 8, 11)), "山の日")
        self.assertEqual(get_holiday_name(date(2026, 9, 21)), "敬老の日")
        self.assertEqual(get_holiday_name(date(2026, 9, 23)), "秋分の日")
        self.assertEqual(get_holiday_name(date(2026, 10, 12)), "スポーツの日")
        self.assertEqual(get_holiday_name(date(2026, 11, 3)), "文化の日")
        self.assertEqual(get_holiday_name(date(2026, 11, 23)), "勤労感謝の日")

    def test_substitute_holiday_2026(self) -> None:
        """2026年5月3日（日曜・憲法記念日）の振替休日が5月6日になること。"""
        self.assertEqual(get_holiday_name(date(2026, 5, 3)), "憲法記念日")
        self.assertEqual(get_holiday_name(date(2026, 5, 4)), "みどりの日")
        self.assertEqual(get_holiday_name(date(2026, 5, 5)), "こどもの日")
        self.assertEqual(get_holiday_name(date(2026, 5, 6)), "振替休日")

    def test_citizens_holiday_2026(self) -> None:
        """2026年9月22日（敬老の日と秋分の日の間）が国民の休日になること。"""
        self.assertEqual(get_holiday_name(date(2026, 9, 22)), "国民の休日")
        self.assertTrue(is_japanese_holiday(date(2026, 9, 22)))

    def test_regular_weekday_is_not_holiday(self) -> None:
        """通常の平日は祝日と判定されないこと。"""
        self.assertIsNone(get_holiday_name(date(2026, 12, 4)))
        self.assertFalse(is_japanese_holiday(date(2026, 12, 4)))


if __name__ == "__main__":
    unittest.main()
