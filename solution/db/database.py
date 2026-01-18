# db/database.py
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import select, insert, update, func
from sqlalchemy.exc import IntegrityError
from configs.settings import settings
from .models import User, Base
from .schemas import (
    UserCreate,
    UserUpdateBase,
    UserResponse,
    UserUpdateByAdmin,
    UserUpdateByUser,
    UserCreateByAdmin,
)
from fastapi import HTTPException, status
from math import ceil
from typing import Optional, Union
from passlib.context import CryptContext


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
                if hasattr(update_data, "role"):
                    values["role"] = update_data.role
                if hasattr(update_data, "isActive"):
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
            if ceil(total / size) <= page:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY)
            # Запрос пользователей с лимитом и смещением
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


db = Database()
