#!/usr/bin/env python3
"""Fill all booking slots for a specific date with random customers using direct SQLite access."""

import csv
import json
import random
import sqlite3
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

TARGET_DATE = date(2025, 9, 30)  # 8 Mehr 1404
DEFAULT_INTERVALS = [
    {"start": "09:30", "end": "12:00"},
    {"start": "13:00", "end": "18:00"},
]
DEFAULT_SLOT_MINUTES = 30
CSV_PATH = Path(__file__).resolve().parent.parent / "test-15-customers.csv"
DB_PATH = Path(__file__).resolve().parent.parent / "barber_reservation.db"
TEHRAN_TZ = ZoneInfo("Asia/Tehran")
UTC_TZ = timezone.utc


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def ensure_service_template(conn: sqlite3.Connection) -> None:
    """Ensure an active day template exists for the target weekday."""

    weekday = TARGET_DATE.weekday()
    intervals_json = json.dumps(DEFAULT_INTERVALS, ensure_ascii=False)

    cur = conn.cursor()
    cur.execute(
        "SELECT id FROM service_day_templates WHERE weekday = ?",
        (weekday,),
    )
    row = cur.fetchone()

    if row is None:
        cur.execute(
            """
            INSERT INTO service_day_templates
                (weekday, slot_minutes, intervals, is_active)
            VALUES (?, ?, ?, 1)
            """,
            (weekday, DEFAULT_SLOT_MINUTES, intervals_json),
        )
    else:
        cur.execute(
            """
            UPDATE service_day_templates
            SET slot_minutes = ?, intervals = ?, is_active = 1, updated_at = CURRENT_TIMESTAMP
            WHERE weekday = ?
            """,
            (DEFAULT_SLOT_MINUTES, intervals_json, weekday),
        )
    conn.commit()


def fetch_admin_hash(conn: sqlite3.Connection) -> str:
    cur = conn.cursor()
    cur.execute(
        "SELECT password_hash FROM users WHERE role = 'admin' ORDER BY id LIMIT 1"
    )
    row = cur.fetchone()
    if row and row[0]:
        return row[0]
    raise RuntimeError("No admin user found to reuse password hash")


def load_customers_from_csv(conn: sqlite3.Connection, password_hash: str) -> None:
    if not CSV_PATH.exists():
        return

    cur = conn.cursor()
    with CSV_PATH.open(encoding="utf-8") as handle:
        reader = csv.reader(handle)
        next(reader, None)  # Skip header
        for row in reader:
            if len(row) < 5:
                continue
            username = row[1].strip()
            first_name = row[2].strip() or "کاربر"
            last_name = row[3].strip() or "جدید"
            email = row[4].strip() or None

            if not username:
                continue

            cur.execute(
                "SELECT 1 FROM users WHERE username = ?",
                (username,),
            )
            if cur.fetchone():
                continue

            cur.execute(
                """
                INSERT INTO users (username, password_hash, first_name, last_name, email, role, is_active)
                VALUES (?, ?, ?, ?, ?, 'customer', 1)
                """,
                (username, password_hash, first_name, last_name, email),
            )
    conn.commit()


def ensure_customers(conn: sqlite3.Connection, required: int) -> list[int]:
    cur = conn.cursor()
    cur.execute(
        "SELECT id FROM users WHERE role = 'customer' AND is_active = 1"
    )
    customers = [row[0] for row in cur.fetchall()]

    if len(customers) >= required:
        return customers

    password_hash = fetch_admin_hash(conn)
    load_customers_from_csv(conn, password_hash)

    cur.execute(
        "SELECT id FROM users WHERE role = 'customer' AND is_active = 1"
    )
    customers = [row[0] for row in cur.fetchall()]

    if len(customers) < required:
        raise RuntimeError("Not enough customers available to fill all slots")

    return customers


def generate_slots() -> list[tuple[datetime, datetime]]:
    slots: list[tuple[datetime, datetime]] = []
    delta = timedelta(minutes=DEFAULT_SLOT_MINUTES)

    for interval in DEFAULT_INTERVALS:
        start_local = datetime.combine(
            TARGET_DATE,
            time.fromisoformat(interval["start"]),
            tzinfo=TEHRAN_TZ,
        )
        end_local = datetime.combine(
            TARGET_DATE,
            time.fromisoformat(interval["end"]),
            tzinfo=TEHRAN_TZ,
        )

        current = start_local
        while current + delta <= end_local:
            slot_start = current.astimezone(UTC_TZ)
            slot_end = (current + delta).astimezone(UTC_TZ)
            slots.append((slot_start, slot_end))
            current += delta

    return slots


def clear_existing_bookings(conn: sqlite3.Connection, day_start: datetime, day_end: datetime) -> None:
    cur = conn.cursor()
    # Remove ISO entries with timezone info
    cur.execute(
        """
        DELETE FROM bookings
        WHERE start_at >= ? AND start_at <= ?
        """,
        (day_start.isoformat(), day_end.isoformat()),
    )

    # Remove legacy naive entries without timezone info
    cur.execute(
        """
        DELETE FROM bookings
        WHERE start_at >= ? AND start_at <= ?
        """,
        (
            day_start.strftime("%Y-%m-%d %H:%M:%S"),
            day_end.strftime("%Y-%m-%d %H:%M:%S"),
        ),
    )
    conn.commit()


def fill_slots(conn: sqlite3.Connection) -> int:
    ensure_service_template(conn)
    slots = generate_slots()
    if not slots:
        raise RuntimeError("Target date has no configured slots")

    # Clear previous bookings for that day so we can fully repopulate
    day_start_tehran = datetime.combine(TARGET_DATE, datetime.min.time(), tzinfo=TEHRAN_TZ)
    day_end_tehran = datetime.combine(TARGET_DATE, datetime.max.time(), tzinfo=TEHRAN_TZ)
    clear_existing_bookings(
        conn,
        day_start_tehran.astimezone(UTC_TZ),
        day_end_tehran.astimezone(UTC_TZ),
    )

    customers = ensure_customers(conn, len(slots))
    if not customers:
        raise RuntimeError("No customers available")

    random.shuffle(customers)
    customer_cycle = customers.copy()

    cur = conn.cursor()
    created = 0
    for start_utc, end_utc in slots:
        start_iso = start_utc.isoformat()
        end_iso = end_utc.isoformat()
        start_db = start_utc.strftime("%Y-%m-%d %H:%M:%S")
        end_db = end_utc.strftime("%Y-%m-%d %H:%M:%S")

        cur.execute(
            "SELECT id FROM bookings WHERE start_at IN (?, ?)",
            (start_db, start_iso),
        )
        if cur.fetchone():
            continue

        if not customer_cycle:
            customer_cycle = customers.copy()
            random.shuffle(customer_cycle)

        user_id = customer_cycle.pop()

        cur.execute(
            """
            INSERT INTO bookings (user_id, start_at, end_at, status, created_by, cancelled_by, cancelled_at)
            VALUES (?, ?, ?, 'reserved', NULL, NULL, NULL)
            """,
            (user_id, start_db, end_db),
        )
        created += 1

    conn.commit()
    return created


def main() -> None:
    conn = get_connection()
    try:
        created = fill_slots(conn)
        print(f"Created {created} bookings for {TARGET_DATE.isoformat()}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
