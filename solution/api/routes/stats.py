from fastapi import APIRouter, Depends, Query, HTTPException
from datetime import datetime, timezone, timedelta
from db.schemas import (
    StatsOverviewResponse,
    TimeSeriesResponse,
    RulesMatchStatsResponse,
    MerchantsRiskResponse,
    UserRiskProfile,
)
from db.database import db
from utils.auth_utils import get_current_user_if_admin
from typing import Optional, Literal


router = APIRouter(prefix="/stats")


@router.get("/overview", response_model=StatsOverviewResponse)
async def get_stats_overview(
    from_: Optional[datetime] = Query(None, alias="from"),
    to: Optional[datetime] = Query(None),
    current_user=Depends(get_current_user_if_admin),
):
    now = datetime.now(timezone.utc)
    if from_ is None and to is None:
        to = now
        from_ = now - timedelta(days=30)
    elif from_ is None or to is None:
        raise HTTPException(
            status_code=422, detail="Both 'from' and 'to' must be provided"
        )
    if from_ >= to:
        raise HTTPException(status_code=422, detail="'from' must be less than 'to'")
    if (to - from_) > timedelta(days=90):
        raise HTTPException(status_code=422, detail="Period cannot exceed 90 days")

    stats = await db.get_stats_overview(from_, to)

    return StatsOverviewResponse(
        from_=from_,
        to=to,
        volume=stats["volume"],
        gmv=stats["gmv"],
        approvalRate=stats["approval_rate"],
        declineRate=stats["decline_rate"],
        topRiskMerchants=stats["top_risk_merchants"],
    )


@router.get("/transactions/timeseries", response_model=TimeSeriesResponse)
async def get_transactions_timeseries(
    from_: datetime = Query(..., alias="from"),
    to: datetime = Query(...),
    groupBy: Literal["hour", "day", "week"] = Query("day"),
    timezone_: str = Query("UTC", alias="timezone"),
    channel: Optional[str] = Query(None),
    current_user=Depends(get_current_user_if_admin),
):

    # Валидация периода
    if from_ >= to:
        raise HTTPException(status_code=422, detail="'from' must be less than 'to'")

    # Проверка ограничений по периоду
    period_length = to - from_
    if groupBy == "hour" and period_length > timedelta(days=7):
        raise HTTPException(
            status_code=422, detail="For 'hour' grouping, period cannot exceed 7 days"
        )
    if groupBy in ["day", "week"] and period_length > timedelta(days=90):
        raise HTTPException(
            status_code=422,
            detail="For 'day' or 'week' grouping, period cannot exceed 90 days",
        )
    points = await db.get_transactions_timeseries(from_, to, groupBy, channel)

    return TimeSeriesResponse(points=points)


@router.get("/rules/matches", response_model=RulesMatchStatsResponse)
async def get_rules_match_stats(
    from_: Optional[datetime] = Query(None, alias="from"),
    to: Optional[datetime] = Query(None),
    top: int = Query(20, ge=1, le=100),
    current_user=Depends(get_current_user_if_admin),
):
    # Только для ADMIN
    if current_user.role != "ADMIN":
        raise HTTPException(status_code=403, detail="FORBIDDEN")

    # Устанавливаем период по умолчанию (последние 30 дней)
    now = datetime.now(timezone.utc)
    if from_ is None and to is None:
        to = now
        from_ = now - timedelta(days=30)
    elif from_ is None or to is None:
        raise HTTPException(
            status_code=422, detail="Both 'from' and 'to' must be provided"
        )

    # Валидация периода
    if from_ >= to:
        raise HTTPException(status_code=422, detail="'from' must be less than 'to'")

    if (to - from_) > timedelta(days=90):
        raise HTTPException(status_code=422, detail="Period cannot exceed 90 days")

    # Получаем статистику из БД
    stats = await db.get_rules_match_stats(from_, to, top)

    return RulesMatchStatsResponse(items=stats)


@router.get("/merchants/risk", response_model=MerchantsRiskResponse)
async def get_merchants_risk_stats(
    from_: Optional[datetime] = Query(None, alias="from"),
    to: Optional[datetime] = Query(None),
    merchantCategoryCode: Optional[str] = Query(None, min_length=4, max_length=4),
    top: int = Query(50, ge=1, le=200),
    current_user=Depends(get_current_user_if_admin),
):
    now = datetime.now(timezone.utc)
    if from_ is None and to is None:
        to = now
        from_ = now - timedelta(days=30)
    elif from_ is None or to is None:
        raise HTTPException(
            status_code=422, detail="Both 'from' and 'to' must be provided"
        )

    # Валидация периода
    if from_ >= to:
        raise HTTPException(status_code=422, detail="'from' must be less than 'to'")
    if (to - from_) > timedelta(days=90):
        raise HTTPException(status_code=422, detail="Period cannot exceed 90 days")

    stats = await db.get_merchants_risk_stats(from_, to, merchantCategoryCode, top)
    return MerchantsRiskResponse(items=stats)


@router.get("/users/{id}/risk-profile", response_model=UserRiskProfile)
async def get_user_risk_profile(
    id: str,
    current_user=Depends(get_current_user_if_admin),
):
    # Проверка существования пользователя
    user = await db.get_user_by_id(id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    profile = await db.get_user_risk_profile(id)
    return UserRiskProfile(**profile)
