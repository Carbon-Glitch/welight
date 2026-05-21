from __future__ import annotations

from datetime import datetime


_WEEKDAY_LABELS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def parse_datetime(value: object) -> datetime | None:
    if isinstance(value, datetime):
        return value
    text = str(value or "").strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = f"{text[:-1]}+00:00"
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def format_absolute_time(value: object) -> str:
    when = parse_datetime(value)
    if when is None:
        return ""
    local_when = when.astimezone()
    weekday = _WEEKDAY_LABELS[local_when.weekday()]
    return local_when.strftime(f"%Y/%m/%d {weekday} %H:%M")


def format_relative_time(value: object, *, now: datetime | None = None) -> str:
    when = parse_datetime(value)
    if when is None:
        return ""
    local_when = when.astimezone()
    local_now = (now or datetime.now().astimezone()).astimezone()
    diff_seconds = int((local_now - local_when).total_seconds())
    if diff_seconds < -60:
        minutes = abs(diff_seconds) // 60
        if minutes < 60:
            return f"{minutes}分钟后"
        hours = minutes // 60
        if hours < 24:
            return f"{hours}小时后"
        return f"{hours // 24}天后"

    seconds = max(0, diff_seconds)
    if seconds < 60:
        return "刚刚"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes}分钟前"
    hours = minutes // 60
    if hours < 24:
        return f"{hours}小时前"
    days = (local_now.date() - local_when.date()).days
    if days <= 0:
        return f"{hours}小时前"
    if days == 1:
        return "昨天"
    if days < 7:
        return f"{days}天前"
    weeks = days // 7
    if weeks < 5:
        return f"{weeks}周前"
    return local_when.strftime("%Y/%m/%d")


def format_time_context(
    value: object,
    *,
    display_time: str = "",
    now: datetime | None = None,
) -> str:
    absolute = format_absolute_time(value)
    relative = format_relative_time(value, now=now)
    if absolute and relative:
        return f"{absolute}，{relative}"
    if absolute:
        return absolute
    return display_time.strip()
