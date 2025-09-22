from datetime import datetime, date, timedelta, timezone
from typing import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker
from zoneinfo import ZoneInfo

from app.main import app
from app.db.session import engine, get_db
from app.db.models import (
    Booking,
    BookingStatus,
    DayLock,
    RoleEnum,
    ServiceDayOverride,
    ServiceDayTemplate,
    User,
    Waitlist,
)
from app.core.security import create_access_token, get_password_hash
from app.core.slots import build_slots_for_date

TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db() -> Generator[Session, None, None]:
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)

TEHRAN_TZ = ZoneInfo("Asia/Tehran")
TEST_TUESDAY = date(2025, 9, 16)


@pytest.fixture
def db() -> Generator[Session, None, None]:
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def auth_headers() -> dict[str, str]:
    token = create_access_token(subject=1)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def ensure_service_template(db: Session) -> Generator[None, None, None]:
    intervals = [
        {"start": "09:30", "end": "12:00"},
        {"start": "13:00", "end": "18:00"},
    ]

    template = (
        db.query(ServiceDayTemplate)
        .filter(ServiceDayTemplate.weekday == 1)
        .one_or_none()
    )

    if template is None:
        template = ServiceDayTemplate(
            weekday=1,
            slot_minutes=30,
            intervals=intervals,
            is_active=True,
        )
        db.add(template)
    else:
        template.slot_minutes = 30
        template.intervals = intervals
        template.is_active = True

    db.query(ServiceDayOverride).delete()
    db.commit()

    yield


@pytest.fixture
def clean_test_data(db: Session) -> Generator[None, None, None]:
    db.query(Booking).filter(Booking.start_at >= datetime(2025, 1, 1, tzinfo=timezone.utc)).delete()
    db.query(DayLock).filter(DayLock.day == TEST_TUESDAY).delete()
    db.commit()

    yield

    db.query(Booking).filter(Booking.start_at >= datetime(2025, 1, 1, tzinfo=timezone.utc)).delete()
    db.query(DayLock).filter(DayLock.day == TEST_TUESDAY).delete()
    db.commit()


class TestSlotsAPI:
    def test_requires_authentication(self):
        response = client.get("/api/v1/slots")
        assert response.status_code == 403

    def test_next_service_day_default(self, auth_headers):
        response = client.get("/api/v1/slots", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == len(data["slots"])
        assert data["schedule_closed"] is False
        assert data["available"] == len([s for s in data["slots"] if s["available"]])

    def test_specific_date_slots(self, auth_headers, clean_test_data):
        response = client.get("/api/v1/slots?date=2025-09-16", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["date_local"] == "2025-09-16"
        assert data["total"] == 15
        assert data["available"] == 15
        assert data["fully_booked"] is False
        assert data["user_can_join_waitlist"] is False
        assert data["user_is_waitlisted"] is False
        first_slot = data["slots"][0]
        last_slot = data["slots"][-1]
        assert first_slot["start_at_local"] == "09:30"
        assert last_slot["start_at_local"] == "17:30"

    def test_invalid_date_format_returns_400(self, auth_headers):
        response = client.get("/api/v1/slots?date=invalid", headers=auth_headers)
        assert response.status_code == 400
        assert "Invalid date format" in response.json()["detail"]

    def test_day_lock_marks_slots_locked(self, auth_headers, db, clean_test_data):
        db.add(DayLock(day=TEST_TUESDAY, reason="Holiday"))
        db.commit()

        response = client.get("/api/v1/slots?date=2025-09-16", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 15
        assert data["available"] == 0
        for slot in data["slots"]:
            assert slot["reason"] == "locked"
            assert slot["available"] is False

    def test_override_closed_returns_no_slots(self, auth_headers, db, clean_test_data):
        override = ServiceDayOverride(
            date=TEST_TUESDAY,
            is_closed=True,
            reason="Maintenance",
            created_by=1,
        )
        db.add(override)
        db.commit()

        response = client.get("/api/v1/slots?date=2025-09-16", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 0
        assert data["schedule_closed"] is True
        assert data["schedule_reason"] in {"Maintenance", "closed"}

    def test_booked_slot_marked_unavailable(self, auth_headers, db, clean_test_data):
        tehran_dt = datetime(2025, 9, 16, 9, 30, tzinfo=TEHRAN_TZ)
        utc_start = tehran_dt.astimezone(timezone.utc)
        utc_end = (tehran_dt + timedelta(minutes=30)).astimezone(timezone.utc)

        booking = Booking(
            user_id=1,
            start_at=utc_start,
            end_at=utc_end,
            status=BookingStatus.reserved,
        )
        db.add(booking)
        db.commit()

        response = client.get("/api/v1/slots?date=2025-09-16", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["available"] == 14
        booked_slot = data["slots"][0]
        assert booked_slot["start_at_local"] == "09:30"
        assert booked_slot["available"] is False
        assert booked_slot["reason"] == "booked"

    def test_fully_booked_waitlist_flag(self, db, clean_test_data):
        # Ensure waitlist tester user exists and has no bookings
        tester = db.query(User).filter(User.username == "waitlist_tester").one_or_none()
        if tester is None:
            tester = User(
                username="waitlist_tester",
                password_hash=get_password_hash("password123"),
                first_name="Waitlist",
                last_name="Tester",
                email="waitlist.tester@example.com",
                role=RoleEnum.customer,
                is_active=True,
            )
            db.add(tester)
            db.commit()
            db.refresh(tester)

        # Clear prior state for this user on the target day
        db.query(Booking).filter(Booking.user_id == tester.id).delete()
        db.query(Waitlist).filter(Waitlist.user_id == tester.id).delete()
        db.commit()

        # Create another user to take the only slot for the override day
        booker = User(
            username="waitlist_booker",
            password_hash=get_password_hash("password123"),
            first_name="Booked",
            last_name="User",
            email="waitlist.booked@example.com",
            role=RoleEnum.customer,
            is_active=True,
        )
        db.add(booker)
        db.commit()
        db.refresh(booker)

        # Override the service day to have a single slot and fill it
        override = ServiceDayOverride(
            date=TEST_TUESDAY,
            slot_minutes=30,
            intervals=[{"start": "09:30", "end": "10:00"}],
            is_closed=False,
            created_by=None,
            reason="Test single slot",
        )
        db.add(override)
        db.commit()

        try:
            slots, _, schedule_closed, _ = build_slots_for_date(db, TEST_TUESDAY)
            assert schedule_closed is False
            assert len(slots) == 1
            slot = slots[0]

            booking = Booking(
                user_id=booker.id,
                start_at=slot.start_at_utc,
                end_at=slot.end_at_utc,
                status=BookingStatus.reserved,
            )
            db.add(booking)
            db.commit()

            headers = {"Authorization": f"Bearer {create_access_token(subject=tester.id)}"}

            response = client.get("/api/v1/slots?date=2025-09-16", headers=headers)
            assert response.status_code == 200
            data = response.json()

            assert data["fully_booked"] is True
            assert data["user_can_join_waitlist"] is True
            assert data["user_is_waitlisted"] is False
            assert data["user_has_reserved_booking"] is False
            assert data["user_has_completed_booking"] is False

        finally:
            db.query(ServiceDayOverride).filter(ServiceDayOverride.id == override.id).delete()
            db.query(Booking).filter(Booking.user_id == tester.id).delete()
            db.query(Waitlist).filter(Waitlist.user_id == tester.id).delete()
            db.query(Booking).filter(Booking.user_id == booker.id).delete()
            db.query(User).filter(User.id == booker.id).delete()
            db.commit()
