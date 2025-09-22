"""Utilities for resolving the working schedule and building slots."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Iterable, List, Optional, Tuple

from sqlalchemy.orm import Session
from zoneinfo import ZoneInfo

from app.db.models import ServiceDayTemplate, ServiceDayOverride

TEHRAN_TZ = ZoneInfo("Asia/Tehran")
DEFAULT_SLOT_MINUTES = 30
SCHEDULE_LOOKAHEAD_DAYS = 90


@dataclass(frozen=True)
class ScheduleInterval:
    """Represents a working interval in local (Tehran) time."""

    start: time
    end: time


@dataclass(frozen=True)
class ServiceSchedule:
    """Concrete schedule resolved for a specific day."""

    slot_minutes: int
    intervals: List[ScheduleInterval]
    source: str  # "override" or "template"
    is_closed: bool = False
    reason: Optional[str] = None


def _parse_time(value: str) -> Optional[time]:
    try:
        return datetime.strptime(value, "%H:%M").time()
    except (ValueError, TypeError):
        return None


def _parse_intervals(raw: Optional[Iterable]) -> List[ScheduleInterval]:
    if not raw:
        return []

    result: List[ScheduleInterval] = []
    for item in raw:
        if isinstance(item, dict):
            start_raw = item.get("start")
            end_raw = item.get("end")
        elif isinstance(item, (list, tuple)) and len(item) == 2:
            start_raw, end_raw = item
        elif isinstance(item, str) and "-" in item:
            start_raw, end_raw = item.split("-", 1)
        else:
            continue

        start = _parse_time(str(start_raw))
        end = _parse_time(str(end_raw))
        if not start or not end:
            continue
        if datetime.combine(date.today(), start) >= datetime.combine(date.today(), end):
            # Ignore invalid or empty ranges
            continue
        result.append(ScheduleInterval(start=start, end=end))

    result.sort(key=lambda interval: interval.start)
    return result


def _resolve_slot_minutes(*values: Optional[int]) -> int:
    for value in values:
        if value and value > 0:
            return value
    return DEFAULT_SLOT_MINUTES


def _get_template(db: Session, weekday: int) -> Optional[ServiceDayTemplate]:
    return (
        db.query(ServiceDayTemplate)
        .filter(ServiceDayTemplate.weekday == weekday)
        .one_or_none()
    )


def _get_override(db: Session, target_date: date) -> Optional[ServiceDayOverride]:
    return (
        db.query(ServiceDayOverride)
        .filter(ServiceDayOverride.date == target_date)
        .one_or_none()
    )


def get_service_schedule(db: Session, target_date: date) -> ServiceSchedule:
    """Resolve the active schedule for the given date."""

    weekday = target_date.weekday()
    template = _get_template(db, weekday)
    override = _get_override(db, target_date)

    # Determine base slot minutes
    template_slot_minutes = template.slot_minutes if template else None
    slot_minutes = _resolve_slot_minutes(
        override.slot_minutes if override else None,
        template_slot_minutes,
        DEFAULT_SLOT_MINUTES,
    )

    # Determine intervals preference order: override > template
    if override and override.intervals is not None:
        intervals_source = override.intervals
    elif template:
        intervals_source = template.intervals
    else:
        intervals_source = None

    intervals = _parse_intervals(intervals_source)

    if override:
        if override.is_closed:
            return ServiceSchedule(
                slot_minutes=slot_minutes,
                intervals=[],
                source="override",
                is_closed=True,
                reason=override.reason or "closed",
            )

        if not intervals:
            # Explicit override but no intervals means closed
            return ServiceSchedule(
                slot_minutes=slot_minutes,
                intervals=[],
                source="override",
                is_closed=True,
                reason=override.reason or "no_intervals",
            )

        return ServiceSchedule(
            slot_minutes=slot_minutes,
            intervals=intervals,
            source="override",
            is_closed=False,
            reason=override.reason,
        )

    # No override: fall back to template
    if not template or not template.is_active:
        reason = "inactive" if template and not template.is_active else "no_template"
        return ServiceSchedule(
            slot_minutes=slot_minutes,
            intervals=[],
            source="template",
            is_closed=True,
            reason=reason,
        )

    if not intervals:
        return ServiceSchedule(
            slot_minutes=slot_minutes,
            intervals=[],
            source="template",
            is_closed=True,
            reason="no_intervals",
        )

    return ServiceSchedule(
        slot_minutes=slot_minutes,
        intervals=intervals,
        source="template",
        is_closed=False,
    )


def build_slots_for_schedule(target_date: date, schedule: ServiceSchedule) -> List[Tuple[datetime, datetime]]:
    """Build UTC slot boundaries for the given date using the resolved schedule."""

    if schedule.is_closed or not schedule.intervals:
        return []

    slots: List[Tuple[datetime, datetime]] = []
    slot_delta_minutes = schedule.slot_minutes
    if slot_delta_minutes <= 0:
        return slots

    for interval in schedule.intervals:
        current_local = datetime.combine(target_date, interval.start, tzinfo=TEHRAN_TZ)
        interval_end_local = datetime.combine(target_date, interval.end, tzinfo=TEHRAN_TZ)

        while current_local < interval_end_local:
            slot_end_local = current_local + timedelta(minutes=slot_delta_minutes)
            if slot_end_local > interval_end_local:
                break
            slots.append(
                (
                    current_local.astimezone(timezone.utc),
                    slot_end_local.astimezone(timezone.utc),
                )
            )
            current_local = slot_end_local

    return slots


def get_tehran_today() -> date:
    return datetime.now(TEHRAN_TZ).date()


def find_next_service_day(
    db: Session,
    start_date: Optional[date] = None,
    *,
    include_start: bool = False,
    lookahead_days: int = SCHEDULE_LOOKAHEAD_DAYS,
) -> date:
    """Find the next date with an open schedule."""

    base_date = start_date or get_tehran_today()
    start_offset = 0 if include_start else 1

    for offset in range(start_offset, lookahead_days + start_offset):
        candidate = base_date + timedelta(days=offset)
        schedule = get_service_schedule(db, candidate)
        if not schedule.is_closed and schedule.intervals:
            return candidate

    raise ValueError("No active service days configured in the next period")
