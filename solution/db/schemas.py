# db/schemas.py
from pydantic import (
    BaseModel,
    Field,
    field_validator,
    ConfigDict,
    validator,
    model_validator,
)
from uuid import UUID as UUIDType
from typing import Optional, List, Dict, Any, Union
from datetime import datetime, timezone, timedelta

from enum import Enum

import re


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


class Location(BaseModel):
    country: str = Field(None, min_length=2, max_length=2)
    city: Optional[str] = Field(None, max_length=128)
    latitude: Optional[float] = None
    longitude: Optional[float] = None

    @field_validator("country", mode="before")
    def country_must_be_uppercase(cls, v):
        if v:
            if not v.isupper():
                raise ValueError("Country must be uppercase")
        return v

    @field_validator("latitude", mode="before")
    def validate_latitude(cls, v):
        if v is not None:
            if v < -90 or v > 90:
                raise ValueError(f"Latitude must be between -90 and 90, got {v}")
        return v

    @field_validator("longitude", mode="before")
    def validate_longitude(cls, v):
        if v is not None:
            if v < -180 or v > 180:
                raise ValueError(f"Longitude must be between -180 and 180, got {v}")
        return v

    @model_validator(mode="before")
    def validate_coordinates(self):
        latitude = self.get("latitude")
        longitude = self.get("longitude")

        if (latitude is not None and longitude is None) or (
            latitude is None and longitude is not None
        ):
            raise ValueError("Latitude and longitude must be provided together")
        return self


# --- Transaction Create ---
class TransactionCreate(BaseModel):
    userId: Optional[str] = None  # Только для ADMIN
    amount: float = Field(..., ge=0.01, le=999999999.99)
    currency: str = Field(..., min_length=3, max_length=3)
    timestamp: datetime
    merchantId: Optional[str] = Field(None, max_length=64)
    merchantCategoryCode: Optional[str] = Field(None, min_length=4, max_length=4)
    ipAddress: Optional[str] = Field(None, max_length=64)
    deviceId: Optional[str] = Field(None, max_length=128)
    channel: Optional[str] = None  # "WEB", "MOBILE", "POS", "OTHER"
    location: Optional[Location] = None
    metadata: Optional[Dict[str, Any]] = None

    @field_validator("userId", mode="before")
    @classmethod
    def uuid_to_str(cls, v):
        if isinstance(v, UUIDType):
            return str(v)
        return v

    @field_validator("currency")
    def currency_must_be_uppercase(cls, v):
        if not v.isupper():
            raise ValueError("Currency must be uppercase")
        return v

    @field_validator("merchantCategoryCode")
    def mcc_must_be_digits(cls, v):
        if v and not v.isdigit():
            raise ValueError("MCC must be 4 digits")
        return v

    @field_validator("timestamp")
    def timestamp_not_too_far_future(cls, v):
        from datetime import datetime, timedelta

        now = datetime.now(v.tzinfo)
        if v > now + timedelta(minutes=5):
            raise ValueError("Timestamp cannot be more than 5 minutes in the future")
        return v


# --- Rule Result ---
class RuleResult(BaseModel):
    ruleId: str
    ruleName: str
    priority: int
    enabled: bool
    matched: bool
    description: str

    @field_validator("ruleId", mode="before")
    @classmethod
    def uuid_to_str(cls, v):
        if isinstance(v, UUIDType):
            return str(v)
        return v


# --- Transaction Response ---
class TransactionResponse(BaseModel):
    id: str
    userId: str
    amount: float
    currency: str
    status: str  # "APPROVED" or "DECLINED"
    merchantId: Optional[str] = None
    merchantCategoryCode: Optional[str] = None
    timestamp: datetime
    ipAddress: Optional[str] = None
    deviceId: Optional[str] = None
    channel: Optional[str] = None
    location: Optional[Location] = None
    isFraud: bool
    createdAt: datetime
    metadata: Optional[Dict[str, Any]] = None

    class Config:
        json_encoders = {datetime: lambda v: v.isoformat().replace("+00:00", "Z")}


# --- Full Transaction Response ---
class TransactionDecision(BaseModel):
    transaction: TransactionResponse
    ruleResults: List[RuleResult]


# --- Filters for GET /transactions ---
class TransactionFilters(BaseModel):
    userId: Optional[str] = None
    status: Optional[str] = None  # "APPROVED", "DECLINED"
    isFraud: Optional[bool] = None
    from_: Optional[datetime] = Field(None, alias="from")
    to: Optional[datetime] = None
    page: int = 0
    size: int = 20

    class Config:
        allow_population_by_field_name = True


class FieldError(BaseModel):
    field: str
    issue: str
    rejectedValue: Optional[Any] = None


class ValidationErrorResponse(BaseModel):
    code: str = "VALIDATION_FAILED"
    message: str = "Некоторые поля не прошли валидацию"
    traceId: str  # UUID для трейсинга
    timestamp: str  # ISO 8601
    path: str
    fieldErrors: List[FieldError]


class PaginatedResponse(BaseModel):
    items: List[TransactionResponse]
    page: int
    size: int
    total: int


class BatchTransactionItem(BaseModel):
    userId: Optional[str] = None
    amount: float = Field(..., ge=0.01, le=999999999.99)
    currency: str = Field(..., min_length=3, max_length=3)
    timestamp: datetime
    merchantId: Optional[str] = Field(None, max_length=64)
    merchantCategoryCode: Optional[str] = Field(None, min_length=4, max_length=4)
    ipAddress: Optional[str] = Field(None, max_length=64)
    deviceId: Optional[str] = Field(None, max_length=128)
    channel: Optional[str] = None
    location: Optional[Location] = None
    metadata: Optional[dict] = None


class BatchTransactionRequest(BaseModel):
    items: List[BatchTransactionItem] = Field(..., min_length=1, max_length=500)


class BatchError(BaseModel):
    code: str
    message: str


class BatchDecisionItem(BaseModel):
    index: int
    decision: TransactionDecision  # ваша существующая модель


class BatchErrorItem(BaseModel):
    index: int
    error: BatchError


class BatchResponse(BaseModel):
    items: List[Union[BatchDecisionItem, BatchErrorItem]]


class TopRiskMerchant(BaseModel):
    merchantId: str
    merchantCategoryCode: Optional[str] = None
    txCount: int
    gmv: float
    declineRate: float


class StatsOverviewResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    from_: datetime = Field(..., alias="from")
    to: datetime
    volume: int
    gmv: float
    approvalRate: float
    declineRate: float
    topRiskMerchants: List[TopRiskMerchant]


class TimeSeriesPoint(BaseModel):
    bucketStart: datetime
    txCount: int
    gmv: float
    approvalRate: float
    declineRate: float


class TimeSeriesResponse(BaseModel):
    points: List[TimeSeriesPoint]


class RuleMatchStats(BaseModel):
    ruleId: str
    ruleName: str
    matches: int
    uniqueUsers: int
    uniqueMerchants: Optional[int] = None
    shareOfDeclines: float


class RulesMatchStatsResponse(BaseModel):
    items: List[RuleMatchStats]


class MerchantRiskStats(BaseModel):
    merchantId: str
    merchantCategoryCode: Optional[str] = None
    txCount: int
    gmv: float
    declineRate: float


class MerchantsRiskResponse(BaseModel):
    items: List[MerchantRiskStats]


class UserRiskProfile(BaseModel):
    userId: str
    txCount_24h: int
    gmv_24h: float
    distinctDevices_24h: int
    distinctIps_24h: int
    distinctCities_24h: int
    declineRate_30d: float
    lastSeenAt: Optional[datetime] = None
