"""日本の国民の祝日・振替休日・国民の休日を判定するモジュール。

内閣府の「国民の祝日に関する法律」に基づき、外部ライブラリなしで
日付から祝日名および祝日判定を行う。
"""

from __future__ import annotations

from datetime import date, timedelta
from functools import lru_cache


def _nth_weekday_of_month(year: int, month: int, weekday: int, nth: int) -> date:
    """指定年月の第 nth 番目の指定曜日（0=月曜〜6=日曜）の日付を返す。"""
    first_day = date(year, month, 1)
    offset = (weekday - first_day.weekday()) % 7
    day = 1 + offset + (nth - 1) * 7
    return date(year, month, day)


def _vernal_equinox_day(year: int) -> int:
    """春分の日の日付（3月の日）を算出する（1980〜2099年対応）。"""
    if 1980 <= year <= 2099:
        return int(20.8431 + 0.242194 * (year - 1980)) - int((year - 1980) / 4)
    if 1948 <= year <= 1979:
        return int(20.8357 + 0.242194 * (year - 1980)) - int((year - 1983) / 4)
    return 20


def _autumnal_equinox_day(year: int) -> int:
    """秋分の日の日付（9月の日）を算出する（1980〜2099年対応）。"""
    if 1980 <= year <= 2099:
        return int(23.2488 + 0.242194 * (year - 1980)) - int((year - 1980) / 4)
    if 1948 <= year <= 1979:
        return int(23.2588 + 0.242194 * (year - 1980)) - int((year - 1983) / 4)
    return 23


@lru_cache(maxsize=64)
def get_holidays_in_year(year: int) -> dict[date, str]:
    """指定年の日本の祝日・振替休日・国民の休日の辞書 `{date: 祝日名}` を返す。"""
    national_holidays: dict[date, str] = {}

    # 固定祝日
    national_holidays[date(year, 1, 1)] = "元日"
    national_holidays[date(year, 2, 11)] = "建国記念の日"

    if year >= 2020:
        national_holidays[date(year, 2, 23)] = "天皇誕生日"
    elif 1989 <= year <= 2018:
        national_holidays[date(year, 12, 23)] = "天皇誕生日"

    national_holidays[date(year, 3, _vernal_equinox_day(year))] = "春分の日"

    if year >= 2007:
        national_holidays[date(year, 4, 29)] = "昭和の日"
        national_holidays[date(year, 5, 4)] = "みどりの日"
    else:
        national_holidays[date(year, 4, 29)] = "みどりの日"

    national_holidays[date(year, 5, 3)] = "憲法記念日"
    national_holidays[date(year, 5, 5)] = "こどもの日"

    # 成人の日（2000年以降は1月第2月曜）
    if year >= 2000:
        national_holidays[_nth_weekday_of_month(year, 1, 0, 2)] = "成人の日"
    else:
        national_holidays[date(year, 1, 15)] = "成人の日"

    # 海の日・山の日・スポーツの日（2020・2021年の五輪特例にも対応）
    if year == 2020:
        national_holidays[date(2020, 7, 23)] = "海の日"
        national_holidays[date(2020, 7, 24)] = "スポーツの日"
        national_holidays[date(2020, 8, 10)] = "山の日"
    elif year == 2021:
        national_holidays[date(2021, 7, 22)] = "海の日"
        national_holidays[date(2021, 7, 23)] = "スポーツの日"
        national_holidays[date(2021, 8, 8)] = "山の日"
    else:
        if year >= 2003:
            national_holidays[_nth_weekday_of_month(year, 7, 0, 3)] = "海の日"
        elif year >= 1996:
            national_holidays[date(year, 7, 20)] = "海の日"

        if year >= 2016:
            national_holidays[date(year, 8, 11)] = "山の日"

        if year >= 2020:
            national_holidays[_nth_weekday_of_month(year, 10, 0, 2)] = "スポーツの日"
        elif year >= 2000:
            national_holidays[_nth_weekday_of_month(year, 10, 0, 2)] = "体育の日"
        else:
            national_holidays[date(year, 10, 10)] = "体育の日"

    # 敬老の日・秋分の日
    if year >= 2003:
        national_holidays[_nth_weekday_of_month(year, 9, 0, 3)] = "敬老の日"
    else:
        national_holidays[date(year, 9, 15)] = "敬老の日"

    national_holidays[date(year, 9, _autumnal_equinox_day(year))] = "秋分の日"
    national_holidays[date(year, 11, 3)] = "文化の日"
    national_holidays[date(year, 11, 23)] = "勤労感謝の日"

    # 皇室慶弔関連の特例祝日（2019年）
    if year == 2019:
        national_holidays[date(2019, 5, 1)] = "天皇の即位の日"
        national_holidays[date(2019, 10, 22)] = "即位礼正殿の儀の行われる日"

    all_holidays = dict(national_holidays)

    # 国民の休日（前日と翌日がともに国民の祝日であり、かつその日が祝日でない場合）
    for holiday_date in sorted(national_holidays):
        next_day = holiday_date + timedelta(days=1)
        day_after_next = holiday_date + timedelta(days=2)
        if day_after_next in national_holidays and next_day not in national_holidays:
            all_holidays[next_day] = "国民の休日"

    # 振替休日（国民の祝日が日曜日の場合、その日後で最も近い国民の祝日でない日）
    for holiday_date in sorted(national_holidays):
        if holiday_date.weekday() == 6:  # 日曜日
            sub_day = holiday_date + timedelta(days=1)
            while sub_day in national_holidays:
                sub_day += timedelta(days=1)
            if sub_day not in all_holidays:
                all_holidays[sub_day] = "振替休日"

    return all_holidays


def get_holiday_name(target_date: date) -> str | None:
    """指定された日付が日本の祝日（振替休日・国民の休日含む）なら祝日名を返す。そうでなければ None を返す。"""
    return get_holidays_in_year(target_date.year).get(target_date)


def is_japanese_holiday(target_date: date) -> bool:
    """指定された日付が日本の祝日（振替休日・国民の休日含む）であるか判定する。"""
    return get_holiday_name(target_date) is not None
