"""Slot utilities built on top of the dynamic service schedule."""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import List, NamedTuple, Optional

from sqlalchemy.orm import Session
from zoneinfo import ZoneInfo

from app.core.schedule import (
    build_slots_for_schedule,
    find_next_service_day,
    get_service_schedule,
)
from app.db.models import Booking, DayLock

TZ_TEHRAN = ZoneInfo("Asia/Tehran")


class Slot(NamedTuple):
    """Internal slot representation with UTC datetimes."""

    start_at_utc: datetime
    end_at_utc: datetime


class SlotOut(NamedTuple):
    """API slot response with availability details."""

    start_at_utc: datetime
    end_at_utc: datetime
    start_at_local: str
    end_at_local: str
    available: bool
    reason: Optional[str] = None


def resolve_target_service_date(db: Session, date_str: Optional[str]) -> date:
    """Resolve which date should be used for slot generation."""

    if date_str:
        try:
            target_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError as exc:  # pragma: no cover - explicit error message tested elsewhere
            raise ValueError(f"Invalid date format: {date_str}. Expected YYYY-MM-DD") from exc
        return target_date

    today_tehran = datetime.now(TZ_TEHRAN).date()
    try:
        return find_next_service_day(db, start_date=today_tehran, include_start=False)
    except ValueError as exc:  # pragma: no cover - guarded by API tests
        raise ValueError("No service days configured") from exc


def build_slots_for_date(db: Session, target_date: date) -> tuple[List[Slot], str, bool, Optional[str]]:
    """Build slots for the date and return schedule metadata."""

    schedule = get_service_schedule(db, target_date)
    raw_slots = build_slots_for_schedule(target_date, schedule)
    slots = [Slot(start_at_utc=start, end_at_utc=end) for start, end in raw_slots]
    return slots, schedule.source, schedule.is_closed, schedule.reason


def annotate_availability(
    slots: List[Slot],
    db: Session,
    target_date: date,
    *,
    schedule_closed: bool,
) -> List[SlotOut]:
    """Annotate generated slots with booking and lock status."""

    if schedule_closed or not slots:
        return []

    # Day locks take precedence over schedule availability
    day_lock = db.query(DayLock).filter(DayLock.day == target_date).one_or_none()
    if day_lock:
        return [
            SlotOut(
                start_at_utc=slot.start_at_utc,
                end_at_utc=slot.end_at_utc,
                start_at_local=slot.start_at_utc.astimezone(TZ_TEHRAN).strftime("%H:%M"),
                end_at_local=slot.end_at_utc.astimezone(TZ_TEHRAN).strftime("%H:%M"),
                available=False,
                reason="locked",
            )
            for slot in slots
        ]

    # Compute bookings on that day
    day_start_tehran = datetime.combine(target_date, datetime.min.time(), tzinfo=TZ_TEHRAN)
    day_end_tehran = datetime.combine(target_date, datetime.max.time(), tzinfo=TZ_TEHRAN)
    day_start_utc = day_start_tehran.astimezone(timezone.utc)
    day_end_utc = day_end_tehran.astimezone(timezone.utc)

    bookings = (
        db.query(Booking)
        .filter(
            Booking.start_at >= day_start_utc,
            Booking.start_at <= day_end_utc,
            Booking.status.in_(["reserved", "done"]),
        )
        .all()
    )
    booked_start_times = {booking.start_at for booking in bookings}

    annotated: List[SlotOut] = []
    for slot in slots:
        start_local = slot.start_at_utc.astimezone(TZ_TEHRAN).strftime("%H:%M")
        end_local = slot.end_at_utc.astimezone(TZ_TEHRAN).strftime("%H:%M")

        if slot.start_at_utc in booked_start_times:
            annotated.append(
                SlotOut(
                    start_at_utc=slot.start_at_utc,
                    end_at_utc=slot.end_at_utc,
                    start_at_local=start_local,
                    end_at_local=end_local,
                    available=False,
                    reason="booked",
                )
            )
        else:
            annotated.append(
                SlotOut(
                    start_at_utc=slot.start_at_utc,
                    end_at_utc=slot.end_at_utc,
                    start_at_local=start_local,
                    end_at_local=end_local,
                    available=True,
                    reason=None,
                )
            )

    return annotated
