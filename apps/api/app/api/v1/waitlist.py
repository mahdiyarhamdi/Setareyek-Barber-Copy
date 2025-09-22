from datetime import datetime, timezone, time
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from zoneinfo import ZoneInfo

from app.db.session import get_db
from app.api.deps import get_current_user
from app.db.models import User, Waitlist, EmailOutbox
from app.api.schemas import WaitlistCreateRequest, WaitlistCreateResponse
from app.core.booking_utils import is_valid_slot_time, is_slot_available
from app.core.audit import audit

router = APIRouter(prefix="/v1/waitlist", tags=["waitlist"])
TZ_TEHRAN = ZoneInfo("Asia/Tehran")


@router.post("", response_model=WaitlistCreateResponse, status_code=status.HTTP_201_CREATED)
async def join_waitlist(
    request: WaitlistCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Join waitlist for a slot.
    
    Rules:
    - Slot must be a valid Tuesday slot
    - Slot must currently be booked (not available)
    - If slot is available, user should book directly instead
    - Idempotent: if already in waitlist, return existing entry
    """
    slot_start_at = request.slot_start_at

    # Validate slot time
    if not is_valid_slot_time(db, slot_start_at):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="زمان اسلات نامعتبر است. لطفاً تاریخ دیگری را انتخاب کنید."
        )

    # Check if slot is available - if so, user should book directly
    if is_slot_available(db, slot_start_at):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="این اسلات در حال حاضر در دسترس است. لطفاً مستقیماً رزرو کنید به جای اضافه شدن به لیست انتظار."
        )

    normalized_email = None
    email_was_updated = False
    if request.email:
        normalized_email = request.email.strip().lower()
        if current_user.email != normalized_email:
            # Ensure email is not used by another user
            email_conflict = (
                db.query(User)
                .filter(User.email == normalized_email, User.id != current_user.id)
                .first()
            )
            if email_conflict:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="این ایمیل قبلاً ثبت شده است."
                )

            current_user.email = normalized_email
            email_was_updated = True

    # Check if user is already in waitlist for this slot (idempotent)
    existing_waitlist = db.query(Waitlist).filter(
        Waitlist.user_id == current_user.id,
        Waitlist.slot_start_at == slot_start_at
    ).first()

    if existing_waitlist:
        if email_was_updated:
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="این ایمیل قبلاً ثبت شده است."
                )
        # Return existing entry with 200 status
        return WaitlistCreateResponse(
            id=existing_waitlist.id,
            slot_start_at=existing_waitlist.slot_start_at,
            created_at=existing_waitlist.created_at
        )
    
    try:
        # Create waitlist entry
        waitlist_entry = Waitlist(
            user_id=current_user.id,
            slot_start_at=slot_start_at,
            created_at=datetime.now(timezone.utc)
        )
        
        db.add(waitlist_entry)
        db.flush()  # Get the ID without committing
        
        # Audit log
        audit(
            db=db,
            action="join_waitlist",
            actor_user_id=current_user.id,
            meta={
                "slot_start_at": slot_start_at.isoformat(),
                "waitlist_id": waitlist_entry.id,
                "email_updated": email_was_updated,
                "email": normalized_email if email_was_updated else current_user.email,
            }
        )

        db.commit()
        db.refresh(waitlist_entry)
        
        return WaitlistCreateResponse(
            id=waitlist_entry.id,
            slot_start_at=waitlist_entry.slot_start_at,
            created_at=waitlist_entry.created_at
        )
        
    except IntegrityError:
        db.rollback()
        if email_was_updated:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="این ایمیل قبلاً ثبت شده است."
            )
        # This might happen in rare race conditions
        # Try to get the existing entry again
        existing = db.query(Waitlist).filter(
            Waitlist.user_id == current_user.id,
            Waitlist.slot_start_at == slot_start_at
        ).first()
        
        if existing:
            return WaitlistCreateResponse(
                id=existing.id,
                slot_start_at=existing.slot_start_at,
                created_at=existing.created_at
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to join waitlist"
            )


def notify_waitlist_on_slot_free(db: Session, slot_start_at: datetime) -> int:
    """
    Create notification queue entries for all users in waitlist when a slot becomes free.
    
    This function should be called whenever a booking is cancelled or a day is locked.
    
    Args:
        db: Database session
        slot_start_at: The slot that became available
        
    Returns:
        int: Number of waitlist entries notified
    """
    # Compute the service day boundaries in Tehran timezone
    service_day = slot_start_at.astimezone(TZ_TEHRAN).date()
    day_start_tehran = datetime.combine(service_day, time.min, tzinfo=TZ_TEHRAN)
    day_end_tehran = datetime.combine(service_day, time.max, tzinfo=TZ_TEHRAN)
    day_start_utc = day_start_tehran.astimezone(timezone.utc)
    day_end_utc = day_end_tehran.astimezone(timezone.utc)

    # Get all waitlist entries registered for any slot on this day
    waitlist_entries = db.query(Waitlist).filter(
        Waitlist.slot_start_at >= day_start_utc,
        Waitlist.slot_start_at <= day_end_utc
    ).all()

    if not waitlist_entries:
        return 0

    # Create email outbox entries for all waitlisted users
    notification_count = 0
    unique_user_ids = {entry.user_id for entry in waitlist_entries}

    for user_id in unique_user_ids:
        user = db.query(User).filter(User.id == user_id).first()
        if user and user.email:
            email_entry = EmailOutbox(
                to_addr=user.email,
                subject="Slot Available - Act Fast!",
                body=(
                    "یک اسلات جدید برای سه‌شنبه "
                    f"{service_day.isoformat()} آزاد شده است. لطفاً هرچه سریع‌تر وارد داشبورد شوید و رزرو را ثبت کنید."
                ),
                kind="waitlist_notify",
                scheduled_at=datetime.now(timezone.utc)
            )
            db.add(email_entry)
            notification_count += 1

    # Log the notification dispatch
    audit(
        db=db,
        action="waitlist_notify_dispatch_queued",
        meta={
            "slot_start_at": slot_start_at.isoformat(),
            "service_day": service_day.isoformat(),
            "count": notification_count,
            "user_ids": list(unique_user_ids),
        }
    )

    return notification_count
