import enum
from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Boolean, Text, Date, ForeignKey, TIMESTAMP
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy import JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from sqlalchemy import Enum as SQLEnum
from .base import Base
import uuid


# Enums
class RoleEnum(str, enum.Enum):
    customer = "customer"
    barber = "barber"
    admin = "admin"


class BookingStatus(str, enum.Enum):
    reserved = "reserved"
    done = "done"
    cancelled = "cancelled"
    no_show = "no_show"


class EmailStatus(str, enum.Enum):
    pending = "pending"
    sent = "sent"
    failed = "failed"


# Base mixin for timestamps
class TimestampMixin:
    created_at = Column(
        TIMESTAMP(timezone=True),
        server_default=func.now(),
        nullable=False
    )
    updated_at = Column(
        TIMESTAMP(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )


# Models
class User(Base, TimestampMixin):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, nullable=False, index=True)
    password_hash = Column(String, nullable=False)
    first_name = Column(String, nullable=False)
    last_name = Column(String, nullable=False)
    email = Column(String, unique=True, nullable=True, index=True)
    role = Column(SQLEnum(RoleEnum), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    
    @property
    def full_name(self) -> str:
        """Get the full name by combining first and last name"""
        return f"{self.first_name} {self.last_name}".strip()

    # Relationships
    bookings = relationship("Booking", foreign_keys="Booking.user_id", back_populates="user")
    created_bookings = relationship("Booking", foreign_keys="Booking.created_by", back_populates="creator")
    waitlist_entries = relationship("Waitlist", back_populates="user")
    audit_logs = relationship("AuditLog", back_populates="actor")
    day_locks = relationship("DayLock", back_populates="locked_by_user")
    booking_holds = relationship("BookingHold", back_populates="user")
    created_schedule_overrides = relationship("ServiceDayOverride", back_populates="created_by_user")


class Booking(Base, TimestampMixin):
    __tablename__ = "bookings"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    start_at = Column(TIMESTAMP(timezone=True), nullable=False, unique=True, index=True)
    end_at = Column(TIMESTAMP(timezone=True), nullable=False, index=True)
    status = Column(SQLEnum(BookingStatus), default=BookingStatus.reserved, nullable=False)
    
    # Audit fields
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    cancelled_by = Column(String(32), nullable=True)  # 'user' or 'admin'
    cancelled_at = Column(TIMESTAMP(timezone=True), nullable=True)

    # Relationships
    user = relationship("User", foreign_keys=[user_id], back_populates="bookings")
    creator = relationship("User", foreign_keys=[created_by], back_populates="created_bookings")
    audit_logs = relationship("AuditLog", back_populates="booking")
    email_outbox = relationship("EmailOutbox", back_populates="booking")


class Waitlist(Base, TimestampMixin):
    __tablename__ = "waitlist"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    slot_start_at = Column(TIMESTAMP(timezone=True), nullable=False, index=True)

    # Relationships
    user = relationship("User", back_populates="waitlist_entries")


class DayLock(Base, TimestampMixin):
    __tablename__ = "day_locks"

    id = Column(Integer, primary_key=True, index=True)
    day = Column(Date, unique=True, nullable=False, index=True)
    reason = Column(Text, nullable=True)
    locked_by = Column(Integer, ForeignKey("users.id"), nullable=True)

    # Relationships
    locked_by_user = relationship("User", back_populates="day_locks")


class AuditLog(Base):
    __tablename__ = "audit_log"

    id = Column(Integer, primary_key=True, index=True)
    action = Column(String(64), nullable=False, index=True)
    actor_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    booking_id = Column(Integer, ForeignKey("bookings.id"), nullable=True)
    meta = Column(JSON, nullable=True)  # Use JSON instead of JSONB for SQLite compatibility
    created_at = Column(
        TIMESTAMP(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True
    )

    # Relationships
    actor = relationship("User", back_populates="audit_logs")
    booking = relationship("Booking", back_populates="audit_logs")


class EmailOutbox(Base, TimestampMixin):
    __tablename__ = "email_outbox"

    id = Column(Integer, primary_key=True, index=True)
    to_addr = Column(Text, nullable=False)
    subject = Column(Text, nullable=False)
    body = Column(Text, nullable=False)
    kind = Column(String(32), nullable=False)
    scheduled_at = Column(TIMESTAMP(timezone=True), nullable=False, index=True)
    sent_at = Column(TIMESTAMP(timezone=True), nullable=True)
    status = Column(SQLEnum(EmailStatus), default=EmailStatus.pending, nullable=False)
    last_error = Column(Text, nullable=True)
    dedupe_key = Column(Text, nullable=True)
    booking_id = Column(Integer, ForeignKey("bookings.id"), nullable=True, index=True)

    # Relationships
    booking = relationship("Booking", back_populates="email_outbox")


class BookingHold(Base, TimestampMixin):
    __tablename__ = "booking_holds"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    slot_start_at = Column(TIMESTAMP(timezone=True), unique=True, nullable=False, index=True)
    expires_at = Column(TIMESTAMP(timezone=True), nullable=False, index=True)

    # Relationships
    user = relationship("User", back_populates="booking_holds")


class ServiceDayTemplate(Base, TimestampMixin):
    __tablename__ = "service_day_templates"

    id = Column(Integer, primary_key=True, index=True)
    weekday = Column(Integer, unique=True, nullable=False, index=True)
    slot_minutes = Column(Integer, nullable=False, default=30)
    intervals = Column(JSON, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)


class ServiceDayOverride(Base, TimestampMixin):
    __tablename__ = "service_day_overrides"

    id = Column(Integer, primary_key=True, index=True)
    date = Column(Date, unique=True, nullable=False, index=True)
    slot_minutes = Column(Integer, nullable=True)
    intervals = Column(JSON, nullable=True)
    is_closed = Column(Boolean, nullable=False, default=False)
    reason = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)

    created_by_user = relationship("User", back_populates="created_schedule_overrides")
