from datetime import datetime, time, timezone
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from typing import Optional

from app.db.session import get_db
from app.api.deps import get_current_user
from app.db.models import User, Booking, BookingStatus, Waitlist
from app.core.slots import (
    annotate_availability,
    build_slots_for_date,
    resolve_target_service_date,
    TZ_TEHRAN,
)
from app.api.schemas import SlotsResponse, SlotOut

router = APIRouter(prefix="/v1/slots", tags=["slots"])


@router.get("", response_model=SlotsResponse)
async def get_slots(
    date: Optional[str] = Query(None, description="Target date in YYYY-MM-DD format"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get available time slots for the configured service days.

    - If no date provided: returns the next available service day
    - If date provided: validates the date and ensures schedule is active
    - Considers day locks and existing bookings
    - All authenticated users can access this endpoint
    """
    try:
        target_date = resolve_target_service_date(db, date)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )

    slots, schedule_source, schedule_closed, schedule_reason = build_slots_for_date(db, target_date)

    annotated_slots = annotate_availability(
        slots,
        db,
        target_date,
        schedule_closed=schedule_closed,
    )

    total_slots = len(annotated_slots)
    available_slots = sum(1 for slot in annotated_slots if slot.available)

    # Compute day bounds in Tehran timezone and convert to UTC for queries
    day_start_tehran = datetime.combine(target_date, time.min, tzinfo=TZ_TEHRAN)
    day_end_tehran = datetime.combine(target_date, time.max, tzinfo=TZ_TEHRAN)
    day_start_utc = day_start_tehran.astimezone(timezone.utc)
    day_end_utc = day_end_tehran.astimezone(timezone.utc)

    # Determine user's booking status for the day
    user_bookings = (
        db.query(Booking)
        .filter(
            Booking.user_id == current_user.id,
            Booking.start_at >= day_start_utc,
            Booking.start_at <= day_end_utc,
            Booking.status.in_([BookingStatus.reserved, BookingStatus.done]),
        )
        .all()
    )

    user_has_reserved_booking = any(booking.status == BookingStatus.reserved for booking in user_bookings)
    user_has_completed_booking = any(booking.status == BookingStatus.done for booking in user_bookings)

    # Check if user already has waitlist entries for the day
    user_is_waitlisted = (
        db.query(Waitlist)
        .filter(
            Waitlist.user_id == current_user.id,
            Waitlist.slot_start_at >= day_start_utc,
            Waitlist.slot_start_at <= day_end_utc,
        )
        .first()
        is not None
    )

    slot_reasons = {slot.reason for slot in annotated_slots if slot.reason}
    fully_booked = (
        total_slots > 0
        and available_slots == 0
        and ("booked" in slot_reasons)
        and not schedule_closed
    )

    user_can_join_waitlist = (
        fully_booked
        and not (user_has_reserved_booking or user_has_completed_booking)
        and not user_is_waitlisted
    )

    response = SlotsResponse(
        date_local=target_date.strftime("%Y-%m-%d"),
        timezone="Asia/Tehran",
        total=total_slots,
        available=available_slots,
        slots=[
            SlotOut(
                start_at_utc=slot.start_at_utc,
                end_at_utc=slot.end_at_utc,
                start_at_local=slot.start_at_local,
                end_at_local=slot.end_at_local,
                available=slot.available,
                reason=slot.reason,
            )
            for slot in annotated_slots
        ],
        schedule_closed=schedule_closed,
        schedule_reason=schedule_reason,
        schedule_source=schedule_source,
        fully_booked=fully_booked,
        user_can_join_waitlist=user_can_join_waitlist,
        user_has_reserved_booking=user_has_reserved_booking,
        user_has_completed_booking=user_has_completed_booking,
        user_is_waitlisted=user_is_waitlisted,
    )

    return response
