from datetime import datetime, timezone, date
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from psycopg.errors import UniqueViolation
from zoneinfo import ZoneInfo

from app.db.session import get_db
from app.api.deps import get_current_user, role_required
from app.db.models import User, Booking, DayLock, BookingStatus, EmailOutbox, RoleEnum, AuditLog
from app.api.schemas import (
    DayLockCreateRequest, DayLockCreateResponse, DayLockOut,
    BookingTransferRequest, BookingTransferResponse,
    AuditLogOut, AuditLogsResponse,
    AdminBookingOut, AdminBookingsResponse
)
from app.core.booking_utils import get_tehran_date
from app.core.audit import audit
from app.api.v1.waitlist import notify_waitlist_on_slot_free

router = APIRouter(prefix="/v1/admin", tags=["admin"])
TEHRAN_TZ = ZoneInfo("Asia/Tehran")


@router.get("/bookings", response_model=AdminBookingsResponse)
async def get_admin_bookings(
    page: int = Query(1, ge=1),
    per_page: int = Query(25, ge=1, le=100),
    status: Optional[str] = Query(None, description="Filter by status (reserved, done, cancelled, no_show)"),
    user_search: Optional[str] = Query(None, description="Search by username or name"),
    user_id: Optional[int] = Query(None, ge=1, description="Filter by user id"),
    from_date: Optional[str] = Query(None, description="Start date filter (YYYY-MM-DD)"),
    to_date: Optional[str] = Query(None, description="End date filter (YYYY-MM-DD)"),
    current_user: User = Depends(role_required([RoleEnum.admin])),
    db: Session = Depends(get_db)
):
    """
    Get all bookings with pagination and filtering.
    
    Only admins can view all bookings.
    """
    try:
        # Build base query with user join
        query = db.query(Booking).join(User, Booking.user_id == User.id)
        
        # Apply filters
        if status:
            try:
                status_enum = BookingStatus(status)
                query = query.filter(Booking.status == status_enum)
            except ValueError:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid status: {status}"
                )
        
        if user_search:
            search_term = f"%{user_search}%"
            query = query.filter(
                User.username.ilike(search_term) |
                User.first_name.ilike(search_term) |
                User.last_name.ilike(search_term)
            )

        if user_id:
            query = query.filter(Booking.user_id == user_id)
        
        if from_date:
            try:
                from_datetime = datetime.strptime(from_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
                query = query.filter(Booking.start_at >= from_datetime)
            except ValueError:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid from_date format. Use YYYY-MM-DD"
                )
        
        if to_date:
            try:
                to_datetime = datetime.strptime(to_date, "%Y-%m-%d").replace(hour=23, minute=59, second=59, tzinfo=timezone.utc)
                query = query.filter(Booking.start_at <= to_datetime)
            except ValueError:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid to_date format. Use YYYY-MM-DD"
                )
        
        # Get total count
        total = query.count()
        
        # Apply pagination
        offset = (page - 1) * per_page
        total_pages = (total + per_page - 1) // per_page
        
        # Get paginated results
        bookings = query.order_by(Booking.start_at.desc()).offset(offset).limit(per_page).all()
        
        # Format response
        bookings_response = []
        for booking in bookings:
            user = db.query(User).filter(User.id == booking.user_id).first()
            
            # Convert to Tehran timezone for display
            start_tehran = booking.start_at.astimezone(TEHRAN_TZ)
            end_tehran = booking.end_at.astimezone(TEHRAN_TZ)
            
            bookings_response.append(AdminBookingOut(
                id=booking.id,
                user_id=booking.user_id,
                user_username=user.username,
                user_first_name=user.first_name,
                user_last_name=user.last_name,
                user_email=user.email,
                start_at=booking.start_at,
                end_at=booking.end_at,
                start_at_local=start_tehran.strftime("%H:%M"),
                end_at_local=end_tehran.strftime("%H:%M"),
                date_local=start_tehran.strftime("%Y-%m-%d"),
                status=booking.status,
                created_at=booking.created_at,
                cancelled_at=booking.cancelled_at,
                cancelled_by=booking.cancelled_by
            ))
        
        return AdminBookingsResponse(
            bookings=bookings_response,
            total=total,
            page=page,
            per_page=per_page,
            total_pages=total_pages
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="خطا در دریافت رزروها"
        )


@router.get("/audit-logs", response_model=AuditLogsResponse)
async def get_audit_logs(
    page: int = Query(1, ge=1),
    per_page: int = Query(25, ge=1, le=100),
    action: Optional[str] = Query(None, description="Filter by action"),
    actor_role: Optional[str] = Query(None, description="Filter by actor role (customer, barber, admin)"),
    from_date: Optional[str] = Query(None, description="Start date filter (YYYY-MM-DD)"),
    to_date: Optional[str] = Query(None, description="End date filter (YYYY-MM-DD)"),
    current_user: User = Depends(role_required([RoleEnum.admin])),
    db: Session = Depends(get_db)
):
    """
    Get audit logs with pagination and filtering.
    
    Only admins can view audit logs.
    """
    try:
        # Build base query
        query = db.query(AuditLog).join(User, AuditLog.actor_user_id == User.id, isouter=True)
        
        # Apply filters
        if action:
            query = query.filter(AuditLog.action.ilike(f"%{action}%"))
        
        if actor_role:
            query = query.filter(User.role == actor_role)
        
        if from_date:
            try:
                from_datetime = datetime.strptime(from_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
                query = query.filter(AuditLog.created_at >= from_datetime)
            except ValueError:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid from_date format. Use YYYY-MM-DD"
                )
        
        if to_date:
            try:
                to_datetime = datetime.strptime(to_date, "%Y-%m-%d").replace(hour=23, minute=59, second=59, tzinfo=timezone.utc)
                query = query.filter(AuditLog.created_at <= to_datetime)
            except ValueError:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid to_date format. Use YYYY-MM-DD"
                )
        
        # Get total count
        total = query.count()
        
        # Apply pagination
        offset = (page - 1) * per_page
        total_pages = (total + per_page - 1) // per_page
        
        # Get paginated results
        audit_logs = query.order_by(AuditLog.created_at.desc()).offset(offset).limit(per_page).all()
        
        # Format response
        logs_response = []
        for log in audit_logs:
            actor_user = db.query(User).filter(User.id == log.actor_user_id).first() if log.actor_user_id else None
            
            logs_response.append(AuditLogOut(
                id=log.id,
                action=log.action,
                actor_user_id=log.actor_user_id,
                actor_username=actor_user.username if actor_user else None,
                actor_name=f"{actor_user.first_name} {actor_user.last_name}" if actor_user else None,
                actor_role=actor_user.role.value if actor_user else None,
                booking_id=log.booking_id,
                meta=log.meta,
                created_at=log.created_at
            ))
        
        return AuditLogsResponse(
            logs=logs_response,
            total=total,
            page=page,
            per_page=per_page,
            total_pages=total_pages
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="خطا در دریافت لاگ‌های سیستم"
        )


@router.get("/day-locks", response_model=List[DayLockOut])
async def get_day_locks(
    current_user: User = Depends(role_required([RoleEnum.admin])),
    db: Session = Depends(get_db)
):
    """
    Get all day locks.
    
    Only admins can view day locks.
    """
    day_locks = db.query(DayLock).order_by(DayLock.day.desc()).all()
    
    return [
        DayLockOut(
            id=lock.id,
            day=str(lock.day),
            reason=lock.reason,
            locked_by=lock.locked_by,
            created_at=lock.created_at
        )
        for lock in day_locks
    ]


@router.post("/day-locks", response_model=DayLockCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_day_lock(
    request: DayLockCreateRequest,
    current_user: User = Depends(role_required([RoleEnum.admin])),
    db: Session = Depends(get_db)
):
    """
    Create a day lock and cancel all bookings for that day.
    
    Only admins can create day locks.
    """
    try:
        # Parse the date
        target_date = datetime.strptime(request.day, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid date format. Use YYYY-MM-DD"
        )
    
    try:
        # Create the day lock
        day_lock = DayLock(
            day=target_date,
            reason=request.reason,
            locked_by=current_user.id
        )
        
        db.add(day_lock)
        db.flush()  # Get the ID without committing
        
        # Find all bookings for this day in Tehran timezone
        day_start_tehran = datetime.combine(target_date, datetime.min.time(), tzinfo=TEHRAN_TZ)
        day_end_tehran = datetime.combine(target_date, datetime.max.time(), tzinfo=TEHRAN_TZ)
        day_start_utc = day_start_tehran.astimezone(timezone.utc)
        day_end_utc = day_end_tehran.astimezone(timezone.utc)
        
        affected_bookings = db.query(Booking).filter(
            Booking.start_at >= day_start_utc,
            Booking.start_at <= day_end_utc,
            Booking.status.in_([BookingStatus.reserved, BookingStatus.done])
        ).all()
        
        cancelled_count = 0
        cancelled_slots = []  # Track slots for waitlist notification
        
        for booking in affected_bookings:
            # Cancel the booking
            booking.status = BookingStatus.cancelled
            booking.cancelled_at = datetime.now(timezone.utc)
            booking.cancelled_by = "admin"
            
            # Create email notification
            user = db.query(User).filter(User.id == booking.user_id).first()
            if user and user.email:
                email_entry = EmailOutbox(
                    to_addr=user.email,
                    subject="Booking Cancelled - Day Locked",
                    body=f"Your booking for {booking.start_at.strftime('%Y-%m-%d %H:%M')} UTC has been cancelled due to: {request.reason}",
                    kind="admin_day_lock_cancel",
                    scheduled_at=datetime.now(timezone.utc)
                )
                db.add(email_entry)
            
            cancelled_slots.append(booking.start_at)
            cancelled_count += 1
            
            # Cancel pending reminders for this booking
            from app.core.notifications import cancel_pending_reminders_for_booking
            cancel_pending_reminders_for_booking(db, booking.id, "day_locked")
        
        # Audit log
        audit(
            db=db,
            action="day_lock_create",
            actor_user_id=current_user.id,
            meta={
                "day": str(target_date),
                "reason": request.reason,
                "affected_bookings": cancelled_count,
                "day_lock_id": day_lock.id
            }
        )
        
        # Notify waitlist users for each cancelled slot
        for slot_start_at in cancelled_slots:
            notify_waitlist_on_slot_free(db, slot_start_at)
        
        db.commit()
        db.refresh(day_lock)
        
        return DayLockCreateResponse(
            id=day_lock.id,
            day=str(day_lock.day),
            reason=day_lock.reason,
            cancelled_count=cancelled_count
        )
        
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Day lock already exists for {request.day}"
        )


@router.delete("/day-locks/{day_lock_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_day_lock(
    day_lock_id: int,
    current_user: User = Depends(role_required([RoleEnum.admin])),
    db: Session = Depends(get_db)
):
    """
    Remove a day lock. 
    
    Note: This does not restore previously cancelled bookings.
    """
    day_lock = db.query(DayLock).filter(DayLock.id == day_lock_id).first()
    if not day_lock:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Day lock not found"
        )
    
    # Audit log
    audit(
        db=db,
        action="day_lock_remove",
        actor_user_id=current_user.id,
        meta={
            "day": str(day_lock.day),
            "reason": day_lock.reason,
            "day_lock_id": day_lock.id
        }
    )
    
    db.delete(day_lock)
    db.commit()


@router.post("/bookings/{booking_id}:transfer", response_model=BookingTransferResponse)
async def transfer_booking(
    booking_id: int,
    request: BookingTransferRequest,
    current_user: User = Depends(role_required([RoleEnum.admin])),
    db: Session = Depends(get_db)
):
    """
    Transfer a booking to another user.
    
    Only admins can transfer bookings.
    The booking must be in the future and in 'reserved' status.
    """
    # Get the booking
    booking = db.query(Booking).filter(Booking.id == booking_id).first()
    if not booking:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Booking not found"
        )
    
    # Check booking status
    if booking.status != BookingStatus.reserved:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only reserved bookings can be transferred"
        )
    
    # Check if booking is in the future
    if booking.start_at <= datetime.now(timezone.utc):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot transfer bookings that have already started or passed"
        )
    
    # Get the new user
    new_user = db.query(User).filter(User.id == request.new_user_id).first()
    if not new_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Target user not found"
        )

    swap_booking: Optional[Booking] = None
    swap_original_user: Optional[User] = None

    if request.swap_booking_id is not None:
        if request.swap_booking_id == booking_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Swap booking must be different from source booking"
            )

        swap_booking = db.query(Booking).filter(Booking.id == request.swap_booking_id).first()
        if not swap_booking:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Swap booking not found"
            )

        if swap_booking.status != BookingStatus.reserved:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only reserved bookings can be swapped"
            )

        if swap_booking.start_at <= datetime.now(timezone.utc):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot swap bookings that have already started or passed"
            )

        if swap_booking.user_id != request.new_user_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Swap booking does not belong to the target user"
            )

        swap_original_user = new_user

        # Ensure both bookings occur on the same Tehran day so users keep a single booking per day
        if get_tehran_date(swap_booking.start_at) != get_tehran_date(booking.start_at):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Swap booking must be on the same day"
            )

    # Check if new user already has a booking on the same day (excluding the swap booking if provided)
    tehran_date = get_tehran_date(booking.start_at)
    day_start_tehran = datetime.combine(tehran_date, datetime.min.time(), tzinfo=TEHRAN_TZ)
    day_end_tehran = datetime.combine(tehran_date, datetime.max.time(), tzinfo=TEHRAN_TZ)
    day_start_utc = day_start_tehran.astimezone(timezone.utc)
    day_end_utc = day_end_tehran.astimezone(timezone.utc)

    conflict_query = db.query(Booking).filter(
        Booking.user_id == request.new_user_id,
        Booking.start_at >= day_start_utc,
        Booking.start_at <= day_end_utc,
        Booking.status.in_([BookingStatus.reserved, BookingStatus.done]),
        Booking.id != booking_id
    )
    if request.swap_booking_id is not None:
        conflict_query = conflict_query.filter(Booking.id != request.swap_booking_id)

    existing_booking = conflict_query.first()

    if existing_booking:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Target user already has a booking on this day"
        )

    try:
        old_user_id = booking.user_id
        old_user = db.query(User).filter(User.id == old_user_id).first()

        def queue_transfer_notifications(target_booking: Booking, previous_user: Optional[User], new_owner: Optional[User]):
            if previous_user and previous_user.email:
                email_entry = EmailOutbox(
                    to_addr=previous_user.email,
                    subject="Booking Transferred",
                    body=f"Your booking for {target_booking.start_at.strftime('%Y-%m-%d %H:%M')} UTC has been transferred to another user. Reason: {request.reason}",
                    kind="transfer_old_user",
                    scheduled_at=datetime.now(timezone.utc)
                )
                db.add(email_entry)

            if new_owner and new_owner.email:
                email_entry = EmailOutbox(
                    to_addr=new_owner.email,
                    subject="Booking Transferred to You",
                    body=f"A booking for {target_booking.start_at.strftime('%Y-%m-%d %H:%M')} UTC has been transferred to you. Reason: {request.reason}",
                    kind="transfer_new_user",
                    scheduled_at=datetime.now(timezone.utc)
                )
                db.add(email_entry)

        # Update ownership (handle swap in two phases to satisfy unique day constraint)
        if swap_booking:
            swap_old_user = swap_original_user
            new_owner_for_swap = old_user

            original_swap_status = swap_booking.status
            original_swap_cancelled_at = swap_booking.cancelled_at
            original_swap_cancelled_by = swap_booking.cancelled_by

            swap_booking.status = BookingStatus.cancelled
            swap_booking.cancelled_at = None
            swap_booking.cancelled_by = None

            db.flush()

            booking.user_id = request.new_user_id
            booking.user = new_user
            db.flush()

            swap_booking.user_id = old_user_id
            if old_user:
                swap_booking.user = old_user
            swap_booking.status = original_swap_status
            swap_booking.cancelled_at = original_swap_cancelled_at
            swap_booking.cancelled_by = original_swap_cancelled_by

            db.flush()

        else:
            booking.user_id = request.new_user_id
            booking.user = new_user
            db.flush()

        from app.core.notifications import update_reminder_recipient, enqueue_booking_reminder

        if swap_booking:
            queue_transfer_notifications(booking, old_user, new_user)
            queue_transfer_notifications(swap_booking, swap_old_user, new_owner_for_swap)

            if new_user.email:
                update_reminder_recipient(db, booking.id, new_user.email)
                enqueue_booking_reminder(db, booking)

            if new_owner_for_swap and new_owner_for_swap.email:
                update_reminder_recipient(db, swap_booking.id, new_owner_for_swap.email)
                enqueue_booking_reminder(db, swap_booking)

            audit(
                db=db,
                action="swap_booking",
                actor_user_id=current_user.id,
                booking_id=booking.id,
                meta={
                    "first_booking_id": booking.id,
                    "second_booking_id": swap_booking.id,
                    "old_user_id": old_user_id,
                    "new_user_id": request.new_user_id,
                    "swap_original_user_id": swap_old_user.id if swap_old_user else None,
                    "reason": request.reason,
                    "first_booking_start_at": booking.start_at.isoformat(),
                    "second_booking_start_at": swap_booking.start_at.isoformat()
                }
            )

            response_swap_id = swap_booking.id
        else:
            queue_transfer_notifications(booking, old_user, new_user)

            if new_user.email:
                update_reminder_recipient(db, booking.id, new_user.email)
                enqueue_booking_reminder(db, booking)

            audit(
                db=db,
                action="transfer_booking",
                actor_user_id=current_user.id,
                booking_id=booking.id,
                meta={
                    "old_user_id": old_user_id,
                    "new_user_id": request.new_user_id,
                    "reason": request.reason,
                    "booking_start_at": booking.start_at.isoformat()
                }
            )

            response_swap_id = None

        db.commit()

        return BookingTransferResponse(
            id=booking.id,
            old_user_id=old_user_id,
            new_user_id=request.new_user_id,
            reason=request.reason,
            swap_booking_id=response_swap_id
        )

    except IntegrityError as e:
        db.rollback()
        if isinstance(e.orig, UniqueViolation):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Target user already has another booking on this day"
            ) from e
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to transfer booking: {str(e)}"
        ) from e

    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to transfer booking: {str(e)}"
        ) from e
