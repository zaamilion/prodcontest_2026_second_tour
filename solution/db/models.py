from sqlalchemy import (
    Column,
    String,
    Integer,
    Boolean,
    Float,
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

GENDER_ENUM = ("MALE", "FEMALE")
MARITAL_STATUS_ENUM = ("SINGLE", "MARRIED", "DIVORCED", "WIDOWED")


class Base(AsyncAttrs, DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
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


class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), nullable=False)
    amount = Column(Float, nullable=False)
    currency = Column(String(3), nullable=False)
    status = Column(String(20), nullable=False)
    merchant_id = Column(String(64))
    merchant_category_code = Column(String(4))
    timestamp = Column(DateTime(timezone=True), nullable=False, index=True)
    ip_address = Column(String(64))
    device_id = Column(String(128))
    channel = Column(String(20))
    location_country = Column(String(2))
    location_city = Column(String(128))
    location_latitude = Column(Float)
    location_longitude = Column(Float)
    is_fraud = Column(Boolean, nullable=False)
    metadata_json = Column("metadata", Text)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class RuleResultDB(Base):
    __tablename__ = "rule_results"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    transaction_id = Column(UUID(as_uuid=True), nullable=False)
    rule_id = Column(UUID(as_uuid=True), nullable=False)
    rule_name = Column(String(120), nullable=False)
    priority = Column(Integer, nullable=False)
    enabled = Column(Boolean, nullable=False)
    matched = Column(Boolean, nullable=False)
    description = Column(String(500), nullable=False)


class UserActivity(Base):
    __tablename__ = "user_activity"

    user_id = Column("userId", UUID(as_uuid=True), primary_key=True)
    last_seen_at = Column(
        "lastSeenAt",
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
