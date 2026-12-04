"""現在時刻と設定に基づき、画面ロック防止を有効にすべきかを判定するスケジューラ。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from deskawake.config import AppConfig, WEEKDAY_LABELS_JA, parse_date_str, parse_time_str
from deskawake.holidays import get_holiday_name


@dataclass(frozen=True)
class ScheduleEvaluation:
    """スケジュール判定の結果を表す不変データクラス。"""

    should_keep_awake: bool
    status_label: str
    reason: str
    day_summary: str


def _is_date_allowed_by_day_rules(target_date: date, config: AppConfig) -> tuple[bool, str]:
    """指定日付が曜日・祝日ルール上、稼働対象かを判定する。"""
    holiday_name = get_holiday_name(target_date)
    weekday_idx = target_date.weekday()  # 0=月 ... 6=日
    weekday_label = WEEKDAY_LABELS_JA[weekday_idx]

    if holiday_name is not None:
        if config.holiday_behavior == "exclude":
            return False, f"祝日（{holiday_name}）のため停止"
        if config.holiday_behavior == "always_on":
            return True, f"祝日（{holiday_name}）稼働対象"
        # follow_weekday の場合は曜日判定へ進む

    if config.weekdays_enabled[weekday_idx]:
        if holiday_name is not None:
            return True, f"{weekday_label}曜日・祝日（{holiday_name}）稼働対象"
        return True, f"{weekday_label}曜日のため稼働対象"

    if weekday_idx >= 5:
        return False, f"{weekday_label}曜日（週末）のため停止"
    return False, f"{weekday_label}曜日は対象外のため停止"


def _is_date_in_range(target_date: date, config: AppConfig) -> tuple[bool, str]:
    """指定日付が設定された有効期間内かを判定する。"""
    if not config.use_date_range:
        return True, ""

    start_d = parse_date_str(config.start_date.strip()) if config.start_date.strip() else None
    end_d = parse_date_str(config.end_date.strip()) if config.end_date.strip() else None

    if start_d and target_date < start_d:
        return False, f"有効期間の開始前（{start_d.isoformat()}〜）"
    if end_d and target_date > end_d:
        return False, f"有効期間の終了後（〜{end_d.isoformat()}）"
    return True, ""


def _build_day_summary(target_date: date) -> str:
    """UI表示用の本日概要文字列（日付・曜日・祝日または平日/週末）を生成する。"""
    weekday_idx = target_date.weekday()
    weekday_label = WEEKDAY_LABELS_JA[weekday_idx]
    holiday_name = get_holiday_name(target_date)
    if holiday_name:
        category = f"祝日（{holiday_name}）"
    elif weekday_idx >= 5:
        category = "土日（休日）"
    else:
        category = "平日"
    return f"{target_date.strftime('%Y/%m/%d')}({weekday_label}) - {category}"


def evaluate_schedule(config: AppConfig, now: datetime | None = None) -> ScheduleEvaluation:
    """設定と指定日時（省略時は現在日時）から画面ロック防止の要否と理由を返す。"""
    current = now or datetime.now()
    today = current.date()
    day_summary = _build_day_summary(today)

    # 1. マスターモード確認
    if config.master_mode == "off":
        return ScheduleEvaluation(
            should_keep_awake=False,
            status_label="停止中",
            reason="手動設定により一時停止中です",
            day_summary=day_summary,
        )

    if config.master_mode == "always_on":
        return ScheduleEvaluation(
            should_keep_awake=True,
            status_label="強制ON（稼働中）",
            reason="スケジュールに関わらず常に画面ロックを防止しています",
            day_summary=day_summary,
        )

    # 2. 時間帯と対象日の決定（日跨ぎシフト対応）
    current_time = current.time().replace(second=0, microsecond=0)
    target_date_for_rules = today

    if config.use_time_range:
        start_hm = parse_time_str(config.start_time.strip())
        end_hm = parse_time_str(config.end_time.strip())

        if start_hm is None or end_hm is None:
            return ScheduleEvaluation(
                should_keep_awake=False,
                status_label="設定エラー",
                reason="時刻の形式が不正なため待機中です",
                day_summary=day_summary,
            )

        start_t = time(start_hm[0], start_hm[1])
        end_t = time(end_hm[0], end_hm[1])

        if start_t == end_t:
            # 開始時刻と終了時刻が同じ場合は終日扱いとする
            pass
        elif start_t < end_t:
            # 通常時間帯（同日内: start_t <= now < end_t）
            if not (start_t <= current_time < end_t):
                return ScheduleEvaluation(
                    should_keep_awake=False,
                    status_label="待機中（時間外）",
                    reason=f"設定時間帯（{config.start_time}〜{config.end_time}）外のため待機中です",
                    day_summary=day_summary,
                )
        else:
            # 日跨ぎ時間帯（例: 22:00〜06:00）
            if current_time >= start_t:
                target_date_for_rules = today
            elif current_time < end_t:
                # 翌日未明分は前日開始の枠として前日の曜日・期間で判定する
                target_date_for_rules = today - timedelta(days=1)
            else:
                return ScheduleEvaluation(
                    should_keep_awake=False,
                    status_label="待機中（時間外）",
                    reason=f"設定時間帯（{config.start_time}〜翌{config.end_time}）外のため待機中です",
                    day_summary=day_summary,
                )

    # 3. 期間チェック
    in_range, range_reason = _is_date_in_range(target_date_for_rules, config)
    if not in_range:
        return ScheduleEvaluation(
            should_keep_awake=False,
            status_label="待機中（期間外）",
            reason=range_reason,
            day_summary=day_summary,
        )

    # 4. 曜日・祝日チェック
    day_allowed, day_reason = _is_date_allowed_by_day_rules(target_date_for_rules, config)
    if not day_allowed:
        return ScheduleEvaluation(
            should_keep_awake=False,
            status_label="待機中（休日・対象外）",
            reason=day_reason,
            day_summary=day_summary,
        )

    # 全条件を満たしている場合は稼働ON
    if config.use_time_range:
        time_info = f"{config.start_time}〜{config.end_time}"
    else:
        time_info = "終日"

    return ScheduleEvaluation(
        should_keep_awake=True,
        status_label="稼働中（ロック防止ON）",
        reason=f"{day_reason}（時間帯: {time_info}）",
        day_summary=day_summary,
    )
