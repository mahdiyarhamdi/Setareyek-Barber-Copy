from datetime import datetime, timezone, date
from typing import Optional
from zoneinfo import ZoneInfo
from sqlalchemy.orm import Session

from app.db.models import Booking, DayLock, BookingStatus
from app.core.schedule import build_slots_for_schedule, find_next_service_day, get_service_schedule

TEHRAN_TZ = ZoneInfo("Asia/Tehran")
CANCELLATION_DEADLINE_MINUTES = 60


def is_valid_slot_time(db: Session, slot_start_at: datetime) -> bool:
    """
    Check if the given UTC datetime is a valid slot according to schedule.
    
    Args:
        db: Database session
        slot_start_at: UTC datetime to check
        
    Returns:
        bool: True if it's a valid slot time
    """
    # Convert to Tehran timezone to check the day
    tehran_dt = slot_start_at.astimezone(TEHRAN_TZ)
    target_date = tehran_dt.date()

    schedule = get_service_schedule(db, target_date)
    if schedule.is_closed or not schedule.intervals:
        return False

    valid_slots = build_slots_for_schedule(target_date, schedule)
    valid_start_times = {start for start, _ in valid_slots}
    return slot_start_at in valid_start_times


def is_day_locked(db: Session, target_date: date) -> bool:
    """
    Check if a specific date is locked.
    
    Args:
        db: Database session
        target_date: Date to check
        
    Returns:
        bool: True if the day is locked
    """
    return db.query(DayLock).filter(DayLock.day == target_date).first() is not None


def has_booking_same_day(db: Session, user_id: int, target_date: date) -> bool:
    """
    Check if user already has a booking on the same Tehran day.
    
    Args:
        db: Database session
        user_id: User ID to check
        target_date: Date to check (in Tehran timezone)
        
    Returns:
        bool: True if user has a booking on this day
    """
    # Convert Tehran date to UTC range
    day_start_tehran = datetime.combine(target_date, datetime.min.time(), tzinfo=TEHRAN_TZ)
    day_end_tehran = datetime.combine(target_date, datetime.max.time(), tzinfo=TEHRAN_TZ)
    day_start_utc = day_start_tehran.astimezone(timezone.utc)
    day_end_utc = day_end_tehran.astimezone(timezone.utc)
    
    existing = db.query(Booking).filter(
        Booking.user_id == user_id,
        Booking.start_at >= day_start_utc,
        Booking.start_at <= day_end_utc,
        Booking.status.in_([BookingStatus.reserved, BookingStatus.done])
    ).first()
    
    return existing is not None


def can_user_cancel(booking: Booking, current_time: Optional[datetime] = None) -> bool:
    """
    Check if user can cancel a booking (60 minutes before start).
    
    Args:
        booking: Booking to check
        current_time: Current time (for testing), defaults to now
        
    Returns:
        bool: True if user can cancel
    """
    if current_time is None:
        current_time = datetime.now(timezone.utc)
    
    time_until_start = booking.start_at - current_time
    return time_until_start.total_seconds() > (CANCELLATION_DEADLINE_MINUTES * 60)


def is_slot_available(db: Session, slot_start_at: datetime) -> bool:
    """
    Check if a slot is available for booking.
    
    Args:
        db: Database session
        slot_start_at: UTC datetime of slot start
        
    Returns:
        bool: True if slot is available
    """
    # Check if slot already has a booking
    existing_booking = db.query(Booking).filter(
        Booking.start_at == slot_start_at,
        Booking.status.in_([BookingStatus.reserved, BookingStatus.done])
    ).first()
    
    return existing_booking is None


def format_local_time(utc_time: datetime) -> str:
    """
    Format UTC datetime to Tehran local time string.
    
    Args:
        utc_time: UTC datetime
        
    Returns:
        str: Time in HH:MM format
    """
    local_time = utc_time.astimezone(TEHRAN_TZ)
    return local_time.strftime("%H:%M")


def get_tehran_date(utc_time: Optional[datetime] = None) -> date:
    """
    Get Tehran date from UTC datetime.
    
    Args:
        utc_time: UTC datetime, defaults to now
        
    Returns:
        date: Date in Tehran timezone
    """
    if utc_time is None:
        utc_time = datetime.now(timezone.utc)
    return utc_time.astimezone(TEHRAN_TZ).date()


def get_next_service_day(db: Session, *, include_today: bool = False) -> date:
    """Get the next available service day based on configured schedule."""

    today = get_tehran_date()
    return find_next_service_day(db, start_date=today, include_start=include_today)
