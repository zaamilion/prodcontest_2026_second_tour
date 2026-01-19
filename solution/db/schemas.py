# db/schemas.py
from pydantic import BaseModel, Field, field_validator, ConfigDict
from uuid import UUID as UUIDType
from typing import Optional, List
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
    email: str = Field(..., max_length=254)
    password: str = Field(..., min_length=8, max_length=72)
    fullName: str = Field(..., min_length=2, max_length=200)
    age: Optional[int] = Field(None, ge=18, le=120)
    region: Optional[str] = Field(None, max_length=32)
    gender: Optional[Gender] = None
    maritalStatus: Optional[MaritalStatus] = None


class UserCreateByAdmin(BaseModel):
    email: str = Field(..., max_length=254)
    password: str = Field(..., min_length=8, max_length=72)
    fullName: str = Field(..., min_length=2, max_length=200)
    age: Optional[int] = Field(None, ge=18, le=120)
    region: Optional[str] = Field(None, max_length=32)
    gender: Optional[Gender] = None
    maritalStatus: Optional[MaritalStatus] = None
    role: str

    model_config = ConfigDict(extra="forbid")


class UserUpdate(BaseModel):
    fullName: str = Field(..., min_length=2, max_length=200)
    age: int | None = Field(..., ge=18, le=120)
    region: str | None = Field(..., max_length=32)
    gender: Gender | None
    maritalStatus: MaritalStatus | None
    role: Optional[str] = None
    isActive: Optional[bool] = None

    model_config = ConfigDict(extra="forbid")


class UserUpdateBase(BaseModel):
    fullName: str = Field(..., min_length=2, max_length=200)
    age: Optional[int] = Field(None, ge=18, le=120)
    region: Optional[str] = Field(None, max_length=32)
    gender: Optional[Gender] = None
    maritalStatus: Optional[MaritalStatus] = None

    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class UserUpdateByUser(UserUpdateBase):
    pass


class UserUpdateByAdmin(UserUpdateBase):
    role: Optional[str] = None
    isActive: Optional[bool] = None


class UserResponse(BaseModel):
    id: str
    email: str
    fullName: str
    age: Optional[int]
    region: Optional[str]
    gender: Optional[Gender]
    maritalStatus: Optional[MaritalStatus]
    role: str
    isActive: bool
    createdAt: datetime
    updatedAt: datetime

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


class LoginRequest(BaseModel):
    email: str = Field(..., max_length=254)
    password: str = Field(..., min_length=8, max_length=72)


class AntiFraudRuleCreate(BaseModel):
    name: str = Field(..., min_length=3, max_length=120)
    description: Optional[str] = Field(None, max_length=500)
    dslExpression: str = Field(..., min_length=3, max_length=2000)
    enabled: bool = True
    priority: int = Field(100, ge=1)  # исправлена опечатка


class AntiFraudRuleUpdate(BaseModel):
    name: str = Field(..., min_length=3, max_length=120)
    description: Optional[str] = Field(None, max_length=500)
    dslExpression: str = Field(..., min_length=3, max_length=2000)
    enabled: bool
    priority: int = Field(..., ge=1)


class AntiFraudRuleResponse(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    dslExpression: str
    enabled: bool
    priority: int
    createdAt: datetime
    updatedAt: datetime

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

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


class DslValidateRequest(BaseModel):
    dslExpression: str = Field(..., min_length=3, max_length=2000)


class DslValidateResponse(BaseModel):
    isValid: bool
    normalizedExpression: Optional[str]
    errors: List[dict]  # [{"code": "...", "message": "..."}]


class AntiFraudRuleCreate(BaseModel):
    name: str = Field(..., min_length=3, max_length=120)
    description: Optional[str] = Field(None, max_length=500)
    dslExpression: str = Field(..., min_length=3, max_length=2000)
    enabled: bool = True
    priority: int = Field(100, ge=1)


class AntiFraudRuleUpdate(AntiFraudRuleCreate):
    pass  # PUT требует все поля
