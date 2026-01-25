# db/database.py
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import select, insert, update, func, distinct
from sqlalchemy.exc import IntegrityError
from sqlalchemy.sql import case, text, distinct
from configs.settings import settings
from .models import User, Base, AntiFraudRule, RuleResultDB, Transaction
from .schemas import (
    UserCreate,
    UserUpdateBase,
    UserResponse,
    UserUpdateByAdmin,
    UserUpdateByUser,
    UserCreateByAdmin,
    AntiFraudRuleResponse,
    AntiFraudRuleCreate,
    AntiFraudRuleUpdate,
    TransactionResponse,
    TransactionDecision,
    RuleResult,
    Location,
)
from fastapi import HTTPException, status
from math import ceil
from typing import Optional, Union, List
from passlib.context import CryptContext
from datetime import datetime, timezone, timedelta
import json


class Database:
    def __init__(self):
        self.database_url = (
            f"postgresql+asyncpg://"
            f"{settings.DB_USER}:{settings.DB_PASSWORD}@"
            f"{settings.DB_HOST}:{settings.DB_PORT}/"
            f"{settings.DB_NAME}"
        )
        self.engine = create_async_engine(
            self.database_url,
            echo=False,
            pool_size=10,
            max_overflow=20,
            pool_pre_ping=True,
        )
        self.async_session = sessionmaker(
            bind=self.engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )

    async def create_tables(self):
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    async def get_user_by_email(self, email: str) -> Optional[UserResponse]:
        async with self.async_session() as session:
            stmt = select(User).where(User.email == email)
            result = await session.execute(stmt)
            user_obj = result.scalar_one_or_none()
            return UserResponse.model_validate(user_obj) if user_obj else None

    async def get_user_password_hash(self, id: str) -> Optional[str]:
        async with self.async_session() as session:
            stmt = select(User).where(User.id == id)
            result = await session.execute(stmt)
            user_obj = result.scalar_one_or_none()
            return user_obj.password if user_obj else None

    async def create_user(self, user_data: UserCreate) -> Optional[UserResponse]:
        async with self.async_session() as session:
            try:
                hashed_password = self._hash_password(user_data.password)

                stmt = (
                    insert(User)
                    .values(
                        email=user_data.email,
                        password=hashed_password,
                        fullName=user_data.fullName,
                        age=user_data.age,
                        region=user_data.region,
                        gender=user_data.gender,
                        maritalStatus=user_data.maritalStatus,
                        isActive=True,
                    )
                    .returning(User)
                )
                result = await session.execute(stmt)
                await session.commit()
                user_obj = result.scalar_one()
                return UserResponse.model_validate(user_obj)
            except IntegrityError:
                await session.rollback()
                return None  # email уже существует

    async def update_user_full(
        self,
        user_id: str,
        update_data: Union[UserUpdateByUser, UserUpdateByAdmin],
        editor_role: str,
    ) -> Optional[UserResponse]:
        async with self.async_session() as session:
            # Базовые поля, которые может менять любой
            values = {
                "fullName": update_data.fullName,
                "age": update_data.age,
                "region": update_data.region,
                "gender": update_data.gender,
                "maritalStatus": update_data.maritalStatus,
            }

            # Только ADMIN может менять role и isActive
            if editor_role == "ADMIN":
                # Добавляем только если они есть в модели (они будут None, если не переданы)
                if hasattr(update_data, "role") and update_data.role is not None:
                    values["role"] = update_data.role
                if (
                    hasattr(update_data, "isActive")
                    and update_data.isActive is not None
                ):
                    values["isActive"] = update_data.isActive

            stmt = (
                update(User).where(User.id == user_id).values(**values).returning(User)
            )
            result = await session.execute(stmt)
            await session.commit()
            user_obj = result.scalar_one_or_none()
            return UserResponse.model_validate(user_obj) if user_obj else None

    async def get_user_by_id(self, user_id: str) -> Optional[UserResponse]:
        async with self.async_session() as session:
            stmt = select(User).where(User.id == user_id)
            result = await session.execute(stmt)
            user_obj = result.scalar_one_or_none()
            return UserResponse.model_validate(user_obj) if user_obj else None

    def _hash_password(self, password: str) -> str:
        pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
        return pwd_context.hash(password)[:72]

    async def create_user_with_role(
        self,
        user_data: Union[UserCreate, UserCreateByAdmin],
        hashed_password: str,
        role: str = "USER",
    ) -> Optional[UserResponse]:
        async with self.async_session() as session:
            try:
                stmt = (
                    insert(User)
                    .values(
                        email=user_data.email,
                        password=hashed_password,
                        fullName=user_data.fullName,
                        age=user_data.age,
                        region=user_data.region,
                        gender=user_data.gender,
                        maritalStatus=user_data.maritalStatus,
                        isActive=True,
                        role=role,
                    )
                    .returning(User)
                )
                result = await session.execute(stmt)
                await session.commit()
                user_obj = result.scalar_one()
                return UserResponse.model_validate(user_obj)
            except IntegrityError:
                await session.rollback()
                return None

    async def deactivate_user(self, user_id: str) -> Optional[UserResponse]:
        async with self.async_session() as session:
            stmt = (
                update(User)
                .where(User.id == user_id)
                .values(isActive=False)
                .returning(User)
            )
            result = await session.execute(stmt)
            await session.commit()
            user_obj = result.scalar_one_or_none()
            return UserResponse.model_validate(user_obj) if user_obj else None

    async def get_users_paginated(self, page: int = 0, size: int = 20) -> dict:
        """
        Возвращает пагинированный список пользователей.
        """
        offset = page * size

        async with self.async_session() as session:
            # Подсчёт общего количества
            total_stmt = select(func.count(User.id))
            total_result = await session.execute(total_stmt)
            total = total_result.scalar_one()
            stmt = select(User).offset(offset).limit(size)
            result = await session.execute(stmt)
            users = result.scalars().all()

            # Конвертация в Pydantic-модели
            items = [UserResponse.model_validate(user) for user in users]

            return {
                "items": items,
                "total": total,
                "page": page,
                "size": size,
                "pages": ceil(total / size) if size > 0 else 0,
            }

    async def create_anti_fraud_rule(
        self, rule_data: AntiFraudRuleCreate
    ) -> Optional[AntiFraudRuleResponse]:
        async with self.async_session() as session:
            try:
                stmt = (
                    insert(AntiFraudRule)
                    .values(
                        name=rule_data.name,
                        description=rule_data.description,
                        dslExpression=rule_data.dslExpression,
                        enabled=rule_data.enabled,
                        priority=rule_data.priority,
                    )
                    .returning(AntiFraudRule)
                )
                result = await session.execute(stmt)
                await session.commit()
                rule_obj = result.scalar_one()
                return AntiFraudRuleResponse.model_validate(rule_obj)
            except IntegrityError as e:
                await session.rollback()
                if "uq_anti_fraud_rule_name" in str(e.orig):
                    raise HTTPException(409, detail="RULE_NAME_ALREADY_EXISTS")
                return None

    async def get_anti_fraud_rule_by_id(
        self, ruleId: str
    ) -> Optional[AntiFraudRuleResponse]:
        async with self.async_session() as session:
            stmt = select(AntiFraudRule).where(AntiFraudRule.id == ruleId)
            result = await session.execute(stmt)
            rule_obj = result.scalar_one_or_none()
            return AntiFraudRuleResponse.model_validate(rule_obj) if rule_obj else None

    async def get_all_anti_fraud_rules(
        self, enabled_only: bool = False
    ) -> List[AntiFraudRuleResponse]:
        async with self.async_session() as session:
            stmt = select(AntiFraudRule)
            if enabled_only:
                stmt = stmt.where(AntiFraudRule.enabled.is_(True))
            stmt = stmt.order_by(AntiFraudRule.priority.asc())
            result = await session.execute(stmt)
            rules = result.scalars().all()
            return [AntiFraudRuleResponse.model_validate(rule) for rule in rules]

    async def update_anti_fraud_rule(
        self, ruleId: str, update_data: AntiFraudRuleUpdate
    ) -> Optional[AntiFraudRuleResponse]:
        async with self.async_session() as session:
            # Фильтруем только переданные поля
            values = {
                k: v for k, v in update_data.model_dump().items() if v is not None
            }
            if not values:
                return await self.get_anti_fraud_rule_by_id(ruleId)

            stmt = (
                update(AntiFraudRule)
                .where(AntiFraudRule.id == ruleId)
                .values(**values)
                .returning(AntiFraudRule)
            )
            result = await session.execute(stmt)
            await session.commit()
            rule_obj = result.scalar_one_or_none()
            return AntiFraudRuleResponse.model_validate(rule_obj) if rule_obj else None

    async def delete_anti_fraud_rule(self, ruleId: str) -> bool:
        async with self.async_session() as session:
            stmt = (
                update(AntiFraudRule)
                .where(AntiFraudRule.id == ruleId)
                .values(enabled=False)
            )
            result = await session.execute(stmt)
            await session.commit()
            return result.rowcount > 0

    async def get_active_anti_fraud_rules(self):
        async with self.async_session() as session:
            stmt = select(AntiFraudRule).where(AntiFraudRule.enabled == True)
            result = await session.execute(stmt)
            return result.scalars().all()

    async def get_user_profile_for_dsl(self, user_id: str) -> dict:
        """Возвращает профиль пользователя для контекста DSL"""
        async with self.async_session() as session:
            stmt = select(User).where(User.id == user_id)
            result = await session.execute(stmt)
            user = result.scalar_one_or_none()
            if not user:
                return {}
            return {"age": user.age, "region": user.region}

    async def create_transaction(
        self,
        user_id: str,
        amount: float,
        currency: str,
        status: str,
        merchant_id: Optional[str],
        merchant_category_code: Optional[str],
        timestamp: datetime,
        ip_address: Optional[str],
        device_id: Optional[str],
        channel: Optional[str],
        location: Optional[Location],
        is_fraud: bool,
        metadata: Optional[str],
    ) -> TransactionResponse:
        async with self.async_session() as session:
            stmt = (
                insert(Transaction)
                .values(
                    user_id=user_id,
                    amount=amount,
                    currency=currency,
                    status=status,
                    merchant_id=merchant_id,
                    merchant_category_code=merchant_category_code,
                    timestamp=timestamp,
                    ip_address=ip_address,
                    device_id=device_id,
                    channel=channel,
                    location_country=location.country if location else None,
                    location_city=location.city if location else None,
                    location_latitude=location.latitude if location else None,
                    location_longitude=location.longitude if location else None,
                    is_fraud=is_fraud,
                    metadata_json=(
                        json.dumps(metadata) if metadata else None
                    ),  # ← Сохраняем как JSON
                )
                .returning(Transaction)
            )
            result = await session.execute(stmt)
            await session.commit()
            tx = result.scalar_one()
            return TransactionResponse(
                id=str(tx.id),
                userId=str(tx.user_id),
                amount=tx.amount,
                currency=tx.currency,
                status=tx.status,
                merchantId=tx.merchant_id,
                merchantCategoryCode=tx.merchant_category_code,
                timestamp=tx.timestamp,
                ipAddress=tx.ip_address,
                deviceId=tx.device_id,
                channel=tx.channel,
                location=(
                    Location(
                        country=tx.location_country,
                        city=tx.location_city,
                        latitude=tx.location_latitude,
                        longitude=tx.location_longitude,
                    )
                    if tx.location_country
                    else None
                ),
                isFraud=tx.is_fraud,
                createdAt=tx.created_at,
                metadata=(
                    json.loads(tx.metadata_json) if tx.metadata_json else None
                ),  # ← ИСПРАВЛЕНО!
            )

    async def save_rule_results(
        self, transaction_id: str, rule_results: List[RuleResult]
    ):
        async with self.async_session() as session:
            for result in rule_results:
                stmt = insert(RuleResultDB).values(
                    transaction_id=transaction_id,
                    rule_id=result.ruleId,
                    rule_name=result.ruleName,
                    priority=result.priority,
                    enabled=result.enabled,
                    matched=result.matched,
                    description=result.description,
                )
                await session.execute(stmt)
            await session.commit()

    async def get_transaction_with_rules(self, transaction_id: str):
        async with self.async_session() as session:
            stmt = select(Transaction).where(Transaction.id == transaction_id)
            result = await session.execute(stmt)
            tx = result.scalar_one_or_none()
            if not tx:
                return None

            rules_stmt = select(RuleResultDB).where(
                RuleResultDB.transaction_id == transaction_id
            )
            rules_result = await session.execute(rules_stmt)
            rules = rules_result.scalars().all()

            rule_results = [
                RuleResult(
                    ruleId=str(r.rule_id),
                    ruleName=r.rule_name,
                    priority=r.priority,
                    enabled=r.enabled,
                    matched=r.matched,
                    description=r.description,
                )
                for r in rules
            ]
            transaction_response = TransactionResponse(
                id=str(tx.id),
                userId=str(tx.user_id),
                amount=tx.amount,
                currency=tx.currency,
                status=tx.status,
                merchantId=tx.merchant_id,
                merchantCategoryCode=tx.merchant_category_code,
                timestamp=tx.timestamp,
                ipAddress=tx.ip_address,
                deviceId=tx.device_id,
                channel=tx.channel,
                location=(
                    Location(
                        country=tx.location_country,
                        city=tx.location_city,
                        latitude=tx.location_latitude,
                        longitude=tx.location_longitude,
                    )
                    if tx.location_country
                    else None
                ),
                isFraud=tx.is_fraud,
                metadata=json.loads(tx.metadata_json) if tx.metadata_json else None,
                createdAt=tx.created_at,
            )

            # Возвращаем TransactionDecision (не TransactionDecisionResponse!)
            return TransactionDecision(
                transaction=transaction_response, ruleResults=rule_results
            )

    async def get_transactions_filtered(
        self,
        user_id: str,
        status: Optional[str] = None,
        is_fraud: Optional[bool] = None,
        from_time: Optional[datetime] = None,
        to_time: Optional[datetime] = None,
        page: int = 0,
        size: int = 20,
    ):
        async with self.async_session() as session:
            stmt = select(Transaction).where(Transaction.user_id == user_id)

            if status:
                stmt = stmt.where(Transaction.status == status)
            if is_fraud is not None:
                stmt = stmt.where(Transaction.is_fraud == is_fraud)
            stmt = stmt.offset(page * size).limit(size)

            result = await session.execute(stmt)
            transactions = result.scalars().all()

            # Для каждого транзакции получаем результаты правил
            results = []
            for tx in transactions:
                full_tx = await self.get_transaction_with_rules(str(tx.id))
                results.append(full_tx)

            return results

    async def get_transactions_with_count(
        self,
        user_id: Optional[str] = None,  # Теперь может быть None
        status: Optional[str] = None,
        is_fraud: Optional[bool] = None,
        from_time: Optional[datetime] = None,
        to_time: Optional[datetime] = None,
        page: int = 0,
        size: int = 20,
    ):
        async with self.async_session() as session:
            # Базовый запрос
            count_stmt = select(func.count(Transaction.id))
            stmt = select(Transaction)

            # Фильтр по пользователю (только если user_id не None)
            if user_id is not None:
                count_stmt = count_stmt.where(Transaction.user_id == user_id)
                stmt = stmt.where(Transaction.user_id == user_id)

            # Остальные фильтры
            if status:
                count_stmt = count_stmt.where(Transaction.status == status)
                stmt = stmt.where(Transaction.status == status)
            if is_fraud is not None:
                count_stmt = count_stmt.where(Transaction.is_fraud == is_fraud)
                stmt = stmt.where(Transaction.is_fraud == is_fraud)
            if from_time:
                count_stmt = count_stmt.where(Transaction.timestamp >= from_time)
                stmt = stmt.where(Transaction.timestamp >= from_time)
            if to_time:
                count_stmt = count_stmt.where(Transaction.timestamp <= to_time)
                stmt = stmt.where(Transaction.timestamp <= to_time)

            # Подсчёт общего количества
            count_result = await session.execute(count_stmt)
            total = count_result.scalar_one()

            # Получение транзакций
            stmt = stmt.order_by(Transaction.timestamp.desc())
            stmt = stmt.offset(page * size).limit(size)

            result = await session.execute(stmt)
            transactions = result.scalars().all()
            full_transactions = []
            for tx in transactions:
                full_tx = await self.get_transaction_with_rules(str(tx.id))
                full_transactions.append(full_tx.transaction)

            return full_transactions, total

    async def get_stats_overview(self, from_time: datetime, to_time: datetime):
        async with self.async_session() as session:
            # Общая статистика
            total_tx = func.count(Transaction.id).label("volume")
            total_gmv = func.sum(Transaction.amount).label("gmv")
            approved_count = func.sum(
                case((Transaction.status == "APPROVED", 1), else_=0)
            ).label("approved_count")

            stmt = select(total_tx, total_gmv, approved_count).where(
                Transaction.timestamp >= from_time, Transaction.timestamp < to_time
            )

            result = await session.execute(stmt)
            row = result.fetchone()

            if not row or row.volume == 0:
                return {
                    "volume": 0,
                    "gmv": 0.0,
                    "approval_rate": 0.0,
                    "decline_rate": 0.0,
                    "top_risk_merchants": [],
                }

            volume = row.volume
            gmv = float(row.gmv) if row.gmv else 0.0
            approved_count = row.approved_count or 0
            approval_rate = round(approved_count / volume, 2)
            decline_rate = round(1 - approval_rate, 2)

            # Топ-10 рисковых мерчантов
            merchant_stats = (
                select(
                    Transaction.merchant_id,
                    Transaction.merchant_category_code,
                    func.count(Transaction.id).label("tx_count"),
                    func.sum(Transaction.amount).label("merchant_gmv"),
                    func.sum(
                        case((Transaction.status == "DECLINED", 1), else_=0)
                    ).label("declined_count"),
                )
                .where(
                    Transaction.timestamp >= from_time,
                    Transaction.timestamp < to_time,
                    Transaction.merchant_id.isnot(None),
                )
                .group_by(Transaction.merchant_id, Transaction.merchant_category_code)
                .having(func.count(Transaction.id) >= 1)
                .order_by(
                    (
                        func.sum(case((Transaction.status == "DECLINED", 1), else_=0))
                        / func.count(Transaction.id)
                    ).desc()
                )
                .limit(10)
            )

            merchant_result = await session.execute(merchant_stats)
            merchants = merchant_result.fetchall()

            top_risk_merchants = []
            for merchant in merchants:
                tx_count = merchant.tx_count
                declined_count = merchant.declined_count or 0
                decline_rate_merchant = (
                    round(declined_count / tx_count, 2) if tx_count > 0 else 0.0
                )

                top_risk_merchants.append(
                    {
                        "merchantId": merchant.merchant_id,
                        "merchantCategoryCode": merchant.merchant_category_code,
                        "txCount": tx_count,
                        "gmv": (
                            float(merchant.merchant_gmv)
                            if merchant.merchant_gmv
                            else 0.0
                        ),
                        "declineRate": decline_rate_merchant,
                    }
                )

            return {
                "volume": volume,
                "gmv": gmv,
                "approval_rate": approval_rate,
                "decline_rate": decline_rate,
                "top_risk_merchants": top_risk_merchants,
            }

    async def get_transactions_timeseries(
        self, from_time: datetime, to_time: datetime, group_by: str, channel: str = None
    ):
        async with self.async_session() as session:
            # Определяем интервал группировки
            if group_by == "hour":
                interval = "1 hour"
                bucket_expr = func.date_trunc("hour", Transaction.timestamp)
            elif group_by == "day":
                interval = "1 day"
                bucket_expr = func.date_trunc("day", Transaction.timestamp)
            elif group_by == "week":
                interval = "1 week"
                # Начало недели (понедельник)
                bucket_expr = func.date_trunc(
                    "week", Transaction.timestamp + text("interval '1 day'")
                ) - text("interval '1 day'")
            else:
                raise ValueError(f"Unsupported group_by: {group_by}")

            # Базовый запрос
            query = select(
                bucket_expr.label("bucket_start"),
                func.count(Transaction.id).label("tx_count"),
                func.sum(Transaction.amount).label("gmv"),
                func.sum(case((Transaction.status == "APPROVED", 1), else_=0)).label(
                    "approved_count"
                ),
            ).where(Transaction.timestamp >= from_time, Transaction.timestamp < to_time)

            # Фильтр по каналу
            if channel:
                query = query.where(Transaction.channel == channel)

            # Группировка и сортировка
            query = query.group_by(bucket_expr).order_by(bucket_expr)

            result = await session.execute(query)
            rows = result.fetchall()

            # Создаём все бакеты в периоде (включая пустые)
            points = []
            current_bucket = from_time.replace(tzinfo=timezone.utc)

            # Определяем шаг
            if group_by == "hour":
                step = timedelta(hours=1)
            elif group_by == "day":
                step = timedelta(days=1)
            elif group_by == "week":
                step = timedelta(weeks=1)

            # Создаём словарь результатов
            results_dict = {}
            for row in rows:
                bucket_key = row.bucket_start.replace(tzinfo=timezone.utc)
                results_dict[bucket_key] = {
                    "tx_count": row.tx_count,
                    "gmv": float(row.gmv) if row.gmv else 0.0,
                    "approved_count": row.approved_count or 0,
                }

            # Заполняем все бакеты
            while current_bucket < to_time:
                bucket_end = current_bucket + step
                if bucket_end > to_time:
                    bucket_end = to_time

                if current_bucket in results_dict:
                    data = results_dict[current_bucket]
                    tx_count = data["tx_count"]
                    gmv = data["gmv"]
                    approved_count = data["approved_count"]
                else:
                    tx_count = 0
                    gmv = 0.0
                    approved_count = 0

                if tx_count > 0:
                    approval_rate = round(approved_count / tx_count, 2)
                    decline_rate = round(1 - approval_rate, 2)
                else:
                    approval_rate = 0.0
                    decline_rate = 0.0

                points.append(
                    {
                        "bucketStart": current_bucket,
                        "txCount": tx_count,
                        "gmv": gmv,
                        "approvalRate": approval_rate,
                        "declineRate": decline_rate,
                    }
                )

                current_bucket = bucket_end

            return points

    async def get_rules_match_stats(
        self, from_time: datetime, to_time: datetime, top: int
    ):
        async with self.async_session() as session:
            # Сначала получаем общее количество DECLINED транзакций в периоде
            total_declined_stmt = select(func.count(Transaction.id)).where(
                Transaction.timestamp >= from_time,
                Transaction.timestamp < to_time,
                Transaction.status == "DECLINED",
            )
            total_result = await session.execute(total_declined_stmt)
            total_declined = total_result.scalar_one() or 0

            if total_declined == 0:
                return []

            # Статистика по правилам
            rule_stats_stmt = (
                select(
                    RuleResultDB.rule_id,
                    RuleResultDB.rule_name,
                    func.count(RuleResultDB.id).label("matches"),
                    func.count(distinct(Transaction.user_id)).label("unique_users"),
                    func.count(distinct(Transaction.merchant_id)).label(
                        "unique_merchants"
                    ),
                )
                .select_from(RuleResultDB)
                .join(Transaction, RuleResultDB.transaction_id == Transaction.id)
                .where(
                    RuleResultDB.matched == True,
                    Transaction.timestamp >= from_time,
                    Transaction.timestamp < to_time,
                )
                .group_by(RuleResultDB.rule_id, RuleResultDB.rule_name)
                .order_by(func.count(RuleResultDB.id).desc())
                .limit(top)
            )

            rule_stats_result = await session.execute(rule_stats_stmt)
            rule_stats_rows = rule_stats_result.fetchall()

            # Для каждого правила считаем shareOfDeclines
            # Нужно получить количество DECLINED транзакций, где сработало это правило
            stats_items = []
            for row in rule_stats_rows:
                # Считаем количество DECLINED транзакций для этого правила
                declined_count_stmt = (
                    select(func.count(distinct(Transaction.id)))
                    .select_from(RuleResultDB)
                    .join(Transaction, RuleResultDB.transaction_id == Transaction.id)
                    .where(
                        RuleResultDB.rule_id == row.rule_id,
                        RuleResultDB.matched == True,
                        Transaction.timestamp >= from_time,
                        Transaction.timestamp < to_time,
                        Transaction.status == "DECLINED",
                    )
                )
                declined_result = await session.execute(declined_count_stmt)
                declined_count = declined_result.scalar_one() or 0

                share_of_declines = (
                    round(declined_count / total_declined, 2)
                    if total_declined > 0
                    else 0.0
                )

                stats_items.append(
                    {
                        "ruleId": str(row.rule_id),
                        "ruleName": row.rule_name,
                        "matches": row.matches,
                        "uniqueUsers": row.unique_users,
                        "uniqueMerchants": (
                            row.unique_merchants if row.unique_merchants else 0
                        ),
                        "shareOfDeclines": share_of_declines,
                    }
                )

            return stats_items

    async def get_merchants_risk_stats(
        self, from_time: datetime, to_time: datetime, mcc: str = None, top: int = 50
    ):
        async with self.async_session() as session:
            query = (
                select(
                    Transaction.merchant_id,
                    Transaction.merchant_category_code,
                    func.count(Transaction.id).label("tx_count"),
                    func.sum(Transaction.amount).label("gmv"),
                    func.sum(
                        case((Transaction.status == "DECLINED", 1), else_=0)
                    ).label("declined_count"),
                )
                .where(
                    Transaction.timestamp >= from_time,
                    Transaction.timestamp < to_time,
                    Transaction.merchant_id.isnot(None),
                )
                .group_by(Transaction.merchant_id, Transaction.merchant_category_code)
                .order_by(
                    (
                        func.sum(case((Transaction.status == "DECLINED", 1), else_=0))
                        / func.count(Transaction.id)
                    ).desc()
                )
                .limit(top)
            )

            if mcc:
                query = query.where(Transaction.merchant_category_code == mcc)

            result = await session.execute(query)
            rows = result.fetchall()

            stats = []
            for row in rows:
                tx_count = row.tx_count
                declined_count = row.declined_count or 0
                decline_rate = (
                    round(declined_count / tx_count, 2) if tx_count > 0 else 0.0
                )

                stats.append(
                    {
                        "merchantId": row.merchant_id,
                        "merchantCategoryCode": row.merchant_category_code,
                        "txCount": tx_count,
                        "gmv": float(row.gmv) if row.gmv else 0.0,
                        "declineRate": decline_rate,
                    }
                )

            return stats

    async def get_user_risk_profile(self, user_id: str):
        async with self.async_session() as session:
            now = datetime.now(timezone.utc)
            past_24h = now - timedelta(hours=24)
            past_30d = now - timedelta(days=30)

            # Метрики за 24 часа
            metrics_24h = select(
                func.count(Transaction.id).label("tx_count"),
                func.sum(Transaction.amount).label("gmv"),
                func.count(distinct(Transaction.device_id)).label("distinct_devices"),
                func.count(distinct(Transaction.ip_address)).label("distinct_ips"),
                func.count(distinct(Transaction.location_city)).label(
                    "distinct_cities"
                ),
                func.max(Transaction.timestamp).label("last_seen"),
            ).where(Transaction.user_id == user_id, Transaction.timestamp >= past_24h)

            result_24h = await session.execute(metrics_24h)
            row_24h = result_24h.fetchone()

            tx_count_24h = row_24h.tx_count or 0
            gmv_24h = float(row_24h.gmv) if row_24h.gmv else 0.0
            distinct_devices_24h = row_24h.distinct_devices or 0
            distinct_ips_24h = row_24h.distinct_ips or 0
            distinct_cities_24h = row_24h.distinct_cities or 0
            last_seen_at = row_24h.last_seen

            # Decline rate за 30 дней
            decline_30d = select(
                func.count(Transaction.id).label("total_tx"),
                func.sum(case((Transaction.status == "DECLINED", 1), else_=0)).label(
                    "declined_tx"
                ),
            ).where(Transaction.user_id == user_id, Transaction.timestamp >= past_30d)

            result_30d = await session.execute(decline_30d)
            row_30d = result_30d.fetchone()

            total_30d = row_30d.total_tx or 0
            declined_30d = row_30d.declined_tx or 0
            decline_rate_30d = (
                round(declined_30d / total_30d, 2) if total_30d > 0 else 0.0
            )

            return {
                "userId": user_id,
                "txCount_24h": tx_count_24h,
                "gmv_24h": gmv_24h,
                "distinctDevices_24h": distinct_devices_24h,
                "distinctIps_24h": distinct_ips_24h,
                "distinctCities_24h": distinct_cities_24h,
                "declineRate_30d": decline_rate_30d,
                "lastSeenAt": last_seen_at,
            }


db = Database()
