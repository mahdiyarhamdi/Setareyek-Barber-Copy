"""Admin endpoints for managing service schedules."""
from __future__ import annotations

from datetime import date, datetime
from typing import Iterable, List, Tuple

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.deps import role_required
from app.api.schemas import (
    ScheduleIntervalModel,
    ScheduleOverrideCreate,
    ScheduleOverrideOut,
    ScheduleTemplateOut,
    ScheduleTemplateUpdate,
)
from app.db.models import RoleEnum, ServiceDayOverride, ServiceDayTemplate, User
from app.db.session import get_db

router = APIRouter(prefix="/v1/admin/schedule", tags=["admin", "schedule"])


HALF_HOUR_MINUTES = 30


def _serialize_intervals(raw_intervals) -> List[ScheduleIntervalModel]:
    if not raw_intervals:
        return []
    result: List[ScheduleIntervalModel] = []
    for item in raw_intervals:
        if isinstance(item, dict):
            start = item.get("start")
            end = item.get("end")
        elif isinstance(item, (list, tuple)) and len(item) == 2:
            start, end = item
        else:
            continue
        try:
            interval = ScheduleIntervalModel(start=str(start), end=str(end))
        except ValueError:
            # Skip invalid intervals silently; validation occurs on write
            continue
        result.append(interval)
    return result


def _dump_intervals(intervals: List[ScheduleIntervalModel] | None):
    if intervals is None:
        return None
    return [interval.model_dump() for interval in intervals]


def _parse_interval_part(value: str) -> Tuple[int, int]:
    try:
        hour, minute = value.split(":", 1)
        hour_int = int(hour)
        minute_int = int(minute)
    except (ValueError, AttributeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid time format, expected HH:MM",
        ) from None

    if hour_int < 0 or hour_int > 23:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Hour must be between 00 and 23",
        )

    if minute_int not in (0, HALF_HOUR_MINUTES):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Time must align to 30-minute increments",
        )

    return hour_int, minute_int


def _validate_half_hour_intervals(intervals: Iterable[ScheduleIntervalModel]) -> None:
    """Ensure intervals are valid, ordered, non-overlapping, and half-hour aligned."""

    last_end: Tuple[int, int] | None = None
    for interval in intervals:
        start_h, start_m = _parse_interval_part(interval.start)
        end_h, end_m = _parse_interval_part(interval.end)

        start_dt = datetime(2000, 1, 1, start_h, start_m)
        end_dt = datetime(2000, 1, 1, end_h, end_m)

        if end_dt <= start_dt:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Interval end must be after start",
            )

        if last_end and datetime(2000, 1, 1, *last_end) > start_dt:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Intervals must be ordered and non-overlapping",
            )

        duration_minutes = int((end_dt - start_dt).total_seconds() // 60)
        if duration_minutes % HALF_HOUR_MINUTES != 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Interval length must be a multiple of 30 minutes",
            )

        last_end = (end_dt.hour, end_dt.minute)


@router.get("/templates", response_model=List[ScheduleTemplateOut])
def list_templates(
    current_user: User = Depends(role_required([RoleEnum.admin])),
    db: Session = Depends(get_db),
):
    templates = (
        db.query(ServiceDayTemplate)
        .order_by(ServiceDayTemplate.weekday)
        .all()
    )
    return [
        ScheduleTemplateOut(
            weekday=template.weekday,
            slot_minutes=template.slot_minutes,
            intervals=_serialize_intervals(template.intervals),
            is_active=template.is_active,
        )
        for template in templates
    ]


@router.put("/templates/{weekday}", response_model=ScheduleTemplateOut)
def upsert_template(
    weekday: int,
    payload: ScheduleTemplateUpdate,
    current_user: User = Depends(role_required([RoleEnum.admin])),
    db: Session = Depends(get_db),
):
    if weekday < 0 or weekday > 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="weekday must be between 0 (Monday) and 6 (Sunday)",
        )

    template = (
        db.query(ServiceDayTemplate)
        .filter(ServiceDayTemplate.weekday == weekday)
        .one_or_none()
    )

    if template is None:
        template = ServiceDayTemplate(weekday=weekday)
        db.add(template)

    if payload.slot_minutes is not None:
        template.slot_minutes = payload.slot_minutes
    if payload.intervals is not None:
        template.intervals = _dump_intervals(payload.intervals)
    if payload.is_active is not None:
        template.is_active = payload.is_active

    db.commit()
    db.refresh(template)

    return ScheduleTemplateOut(
        weekday=template.weekday,
        slot_minutes=template.slot_minutes,
        intervals=_serialize_intervals(template.intervals),
        is_active=template.is_active,
    )


@router.get("/overrides", response_model=List[ScheduleOverrideOut])
def list_overrides(
    current_user: User = Depends(role_required([RoleEnum.admin])),
    db: Session = Depends(get_db),
):
    overrides = (
        db.query(ServiceDayOverride)
        .order_by(ServiceDayOverride.date)
        .all()
    )
    return [
        ScheduleOverrideOut(
            id=override.id,
            date=override.date,
            slot_minutes=override.slot_minutes,
            intervals=_serialize_intervals(override.intervals),
            is_closed=override.is_closed,
            reason=override.reason,
            created_by=override.created_by,
            created_at=override.created_at,
        )
        for override in overrides
    ]


@router.post("/overrides", response_model=ScheduleOverrideOut)
def create_or_update_override(
    payload: ScheduleOverrideCreate,
    response: Response,
    current_user: User = Depends(role_required([RoleEnum.admin])),
    db: Session = Depends(get_db),
):
    today = date.today()
    if payload.date < today:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only future dates can be updated",
        )

    override = (
        db.query(ServiceDayOverride)
        .filter(ServiceDayOverride.date == payload.date)
        .one_or_none()
    )

    created = False
    if override is None:
        override = ServiceDayOverride(date=payload.date, created_by=current_user.id)
        db.add(override)
        created = True

    if payload.slot_minutes is not None:
        override.slot_minutes = payload.slot_minutes

    if payload.is_closed is True:
        override.is_closed = True
        override.intervals = []
    elif payload.is_closed is False:
        override.is_closed = False
        if payload.intervals is not None:
            _validate_half_hour_intervals(payload.intervals)
            override.intervals = _dump_intervals(payload.intervals)
        elif override.intervals:
            # Ensure existing data remains valid when not overwritten
            existing_intervals = _serialize_intervals(override.intervals)
            _validate_half_hour_intervals(existing_intervals)
    else:
        # No explicit change to closed flag, but intervals can still be updated
        if payload.intervals is not None:
            _validate_half_hour_intervals(payload.intervals)
            override.intervals = _dump_intervals(payload.intervals)
        elif override.intervals:
            existing_intervals = _serialize_intervals(override.intervals)
            _validate_half_hour_intervals(existing_intervals)

    override.reason = payload.reason

    db.commit()
    db.refresh(override)

    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK

    return ScheduleOverrideOut(
        id=override.id,
        date=override.date,
        slot_minutes=override.slot_minutes,
        intervals=_serialize_intervals(override.intervals),
        is_closed=override.is_closed,
        reason=override.reason,
        created_by=override.created_by,
        created_at=override.created_at,
    )


@router.delete("/overrides/{override_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_override(
    override_id: int,
    current_user: User = Depends(role_required([RoleEnum.admin])),
    db: Session = Depends(get_db),
):
    override = db.query(ServiceDayOverride).filter(ServiceDayOverride.id == override_id).one_or_none()
    if not override:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Override not found")

    db.delete(override)
    db.commit()
