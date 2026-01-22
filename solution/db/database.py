# db/database.py
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import select, insert, update, func
from sqlalchemy.exc import IntegrityError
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
from datetime import datetime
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
            # Получаем транзакцию
            stmt = select(Transaction).where(Transaction.id == transaction_id)
            result = await session.execute(stmt)
            tx = result.scalar_one_or_none()
            if not tx:
                return None

            # Получаем результаты правил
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

            # Создаём TransactionResponse (обязательно с timestamp!)
            transaction_response = TransactionResponse(
                id=str(tx.id),
                userId=str(tx.user_id),
                amount=tx.amount,
                currency=tx.currency,
                status=tx.status,
                merchantId=tx.merchant_id,
                merchantCategoryCode=tx.merchant_category_code,
                timestamp=tx.timestamp,  # ← Обязательное поле!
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


db = Database()
