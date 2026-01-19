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
    UniqueConstraint,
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
    fullName = Column(String(200), nullable=False)
    age = Column(Integer, CheckConstraint("age >= 18 AND age <= 120"), nullable=True)
    region = Column(String(32), nullable=True)
    gender = Column(SQLEnum(*GENDER_ENUM, name="gender_enum"), nullable=True)
    maritalStatus = Column(
        SQLEnum(*MARITAL_STATUS_ENUM, name="marital_status_enum"), nullable=True
    )
    isActive = Column(Boolean, default=True, nullable=False)
    createdAt = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updatedAt = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    role = Column(String(20), default="USER", nullable=False)


class AntiFraudRule(Base):
    __tablename__ = "anti_fraud_rules"
    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        unique=True,
        nullable=False,
    )
    name = Column(String(120), nullable=False)
    description = Column(Text)
    dslExpression = Column(String(2000), nullable=False)
    enabled = Column(Boolean, default=True, nullable=False)
    priority = Column(Integer, default=100, nullable=False)
    createdAt = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updatedAt = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (UniqueConstraint("name", name="uq_anti_fraud_rule_name"),)
