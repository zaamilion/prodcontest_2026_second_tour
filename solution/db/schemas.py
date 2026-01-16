# db/schemas.py
from pydantic import BaseModel, EmailStr, Field, field_validator
from uuid import UUID as UUIDType
from typing import Optional
from datetime import datetime, timezone
from enum import Enum


class Gender(str, Enum):
    MALE = "MALE"
    FEMALE = "FEMALE"


class MaritalStatus(str, Enum):
    SINGLE = "SINGLE"
    MARRIED = "MARRIED"
    DIVORCED = "DIVORCED"
    WIDOWED = "WIDOWED"


class UserCreate(BaseModel):
    email: EmailStr = Field(..., max_length=254)
    password: str = Field(..., min_length=8, max_length=72)
    full_name: str = Field(..., min_length=2, max_length=200)
    age: Optional[int] = Field(None, ge=18, le=120)
    region: Optional[str] = Field(None, max_length=32)
    gender: Optional[Gender] = None
    marital_status: Optional[MaritalStatus] = None


class UserUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=200)
    age: Optional[int] = Field(None, ge=18, le=120)
    region: Optional[str] = Field(None, max_length=32)
    gender: Optional[Gender] = None
    marital_status: Optional[MaritalStatus] = None


class UserResponse(BaseModel):
    id: str
    email: EmailStr
    full_name: str
    age: Optional[int]
    region: Optional[str]
    gender: Optional[Gender]
    marital_status: Optional[MaritalStatus]
    role: str
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

    @field_validator("id", mode="before")
    @classmethod
    def uuid_to_str(cls, v):
        if isinstance(v, UUIDType):
            return str(v)
        return v

    def datetime_to_iso(cls, v):
        if v and v.tzinfo is None:
            v = v.replace(tzinfo=timezone.utc)
        return v.isoformat().replace("+00:00", "Z")
