from datetime import datetime, date
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, EmailStr, field_validator

from app.db.models import BookingStatus


class SlotOut(BaseModel):
    """Output slot with availability information."""
    start_at_utc: datetime
    end_at_utc: datetime
    start_at_local: str  # HH:MM format in Tehran timezone
    end_at_local: str    # HH:MM format in Tehran timezone
    available: bool
    reason: Optional[str] = None


class SlotsResponse(BaseModel):
    """Response for slots endpoint."""
    date_local: str  # YYYY-MM-DD format
    timezone: str = "Asia/Tehran"
    total: int
    available: int
    slots: List[SlotOut]
    schedule_closed: bool = False
    schedule_reason: Optional[str] = None
    schedule_source: Optional[str] = None
    fully_booked: bool = False
    user_can_join_waitlist: bool = False
    user_has_reserved_booking: bool = False
    user_has_completed_booking: bool = False
    user_is_waitlisted: bool = False


class ScheduleIntervalModel(BaseModel):
    """Time interval in HH:MM format."""

    start: str
    end: str

    @field_validator("start", "end")
    @classmethod
    def validate_time_format(cls, value: str) -> str:
        try:
            datetime.strptime(value, "%H:%M")
        except ValueError as exc:  # pragma: no cover - validated in service layer tests
            raise ValueError("Invalid time format. Use HH:MM") from exc
        return value


class ScheduleTemplateOut(BaseModel):
    weekday: int
    slot_minutes: int
    intervals: List[ScheduleIntervalModel]
    is_active: bool


class ScheduleTemplateUpdate(BaseModel):
    slot_minutes: Optional[int] = None
    intervals: Optional[List[ScheduleIntervalModel]] = None
    is_active: Optional[bool] = None

    @field_validator("slot_minutes")
    @classmethod
    def validate_slot_minutes(cls, value: Optional[int]) -> Optional[int]:
        if value is not None and value <= 0:
            raise ValueError("slot_minutes must be greater than 0")
        return value


class ScheduleOverrideOut(BaseModel):
    id: int
    date: date
    slot_minutes: Optional[int] = None
    intervals: Optional[List[ScheduleIntervalModel]] = None
    is_closed: bool
    reason: Optional[str] = None
    created_by: Optional[int] = None
    created_at: datetime


class ScheduleOverrideCreate(BaseModel):
    date: date
    slot_minutes: Optional[int] = None
    intervals: Optional[List[ScheduleIntervalModel]] = None
    is_closed: Optional[bool] = False
    reason: Optional[str] = None

    @field_validator("slot_minutes")
    @classmethod
    def validate_slot_minutes(cls, value: Optional[int]) -> Optional[int]:
        if value is not None and value <= 0:
            raise ValueError("slot_minutes must be greater than 0")
        return value


# Booking schemas
class BookingCreateRequest(BaseModel):
    """Request to create a booking."""
    slot_start_at: datetime  # UTC datetime


class BookingOut(BaseModel):
    """Output booking information."""
    id: int
    start_at: datetime  # UTC
    end_at: datetime    # UTC
    start_at_local: str  # HH:MM format in Tehran timezone
    end_at_local: str    # HH:MM format in Tehran timezone
    status: BookingStatus
    created_at: datetime
    cancelled_at: Optional[datetime] = None
    cancelled_by: Optional[str] = None
    
    model_config = {"from_attributes": True}


class BookingCreateResponse(BaseModel):
    """Response after creating a booking."""
    id: int
    start_at: datetime
    end_at: datetime
    status: BookingStatus


# Waitlist schemas
class WaitlistCreateRequest(BaseModel):
    """Request to join waitlist."""
    slot_start_at: datetime  # UTC datetime
    email: Optional[EmailStr] = None


class WaitlistCreateResponse(BaseModel):
    """Response after joining waitlist."""
    id: int
    slot_start_at: datetime
    created_at: datetime


# Admin schemas
class DayLockCreateRequest(BaseModel):
    """Request to create a day lock."""
    day: str  # YYYY-MM-DD format
    reason: str


class DayLockCreateResponse(BaseModel):
    """Response after creating day lock."""
    id: int
    day: str
    reason: str
    cancelled_count: int


class DayLockOut(BaseModel):
    """Day lock output model."""
    id: int
    day: str
    reason: Optional[str] = None
    locked_by: Optional[int] = None
    created_at: datetime


class NextAvailableTuesdayResponse(BaseModel):
    """Response with the next available (unlocked) Tuesday."""
    day: str


class BookingTransferRequest(BaseModel):
    """Request to transfer a booking."""
    new_user_id: int
    reason: str
    swap_booking_id: Optional[int] = None


class BookingTransferResponse(BaseModel):
    """Response after transferring booking."""
    id: int
    old_user_id: int
    new_user_id: int
    reason: str
    swap_booking_id: Optional[int] = None


# Audit Log schemas
class AuditLogOut(BaseModel):
    """Audit log output model."""
    id: int
    action: str
    actor_user_id: Optional[int] = None
    actor_username: Optional[str] = None
    actor_name: Optional[str] = None
    actor_role: Optional[str] = None
    booking_id: Optional[int] = None
    meta: Optional[Dict[str, Any]] = None
    created_at: datetime


class AuditLogsResponse(BaseModel):
    """Paginated audit logs response."""
    logs: List[AuditLogOut]
    total: int
    page: int
    per_page: int
    total_pages: int


# Admin Bookings schemas
class AdminBookingOut(BaseModel):
    """Admin booking output model."""
    id: int
    user_id: int
    user_username: str
    user_first_name: str
    user_last_name: str
    user_email: Optional[str] = None
    start_at: datetime
    end_at: datetime
    start_at_local: str  # HH:MM format in Tehran timezone
    end_at_local: str    # HH:MM format in Tehran timezone
    date_local: str      # YYYY-MM-DD format in Tehran timezone
    status: BookingStatus
    created_at: datetime
    cancelled_at: Optional[datetime] = None
    cancelled_by: Optional[str] = None


class AdminBookingsResponse(BaseModel):
    """Paginated admin bookings response."""
    bookings: List[AdminBookingOut]
    total: int
    page: int
    per_page: int
    total_pages: int
