# db/models.py
from sqlalchemy import (
    Column,
    String,
    Integer,
    Boolean,
    DateTime,
    Text,
    CheckConstraint,
    Enum as SQLEnum,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.asyncio import AsyncAttrs
from sqlalchemy.orm import DeclarativeBase
from datetime import datetime, timezone
import uuid

# Перечисления
GENDER_ENUM = ("MALE", "FEMALE")
MARITAL_STATUS_ENUM = ("SINGLE", "MARRIED", "DIVORCED", "WIDOWED")


class Base(AsyncAttrs, DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,  # генерируем UUID4 (рекомендуется вместо UUID1)
        unique=True,
        nullable=False,
    )
    email = Column(String(254), unique=True, nullable=False, index=True)
    password = Column(String(72), nullable=False)
    full_name = Column(String(200), nullable=False)
    age = Column(Integer, CheckConstraint("age >= 18 AND age <= 120"), nullable=True)
    region = Column(String(32), nullable=True)
    gender = Column(SQLEnum(*GENDER_ENUM, name="gender_enum"), nullable=True)
    marital_status = Column(
        SQLEnum(*MARITAL_STATUS_ENUM, name="marital_status_enum"), nullable=True
    )
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    role = Column(String(20), default="USER", nullable=False)
