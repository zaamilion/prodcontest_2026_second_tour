# db/database.py
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import select, insert, update
from sqlalchemy.exc import IntegrityError
from configs.settings import settings
from .models import User, Base
from .schemas import UserCreate, UserUpdate, UserResponse
from typing import Optional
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
                        full_name=user_data.full_name,
                        age=user_data.age,
                        region=user_data.region,
                        gender=user_data.gender,
                        marital_status=user_data.marital_status,
                        is_active=True,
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

    async def update_user(
        self, user_id: str, update_data: UserUpdate
    ) -> Optional[UserResponse]:
        async with self.async_session() as session:
            values = {k: v for k, v in update_data.dict().items() if v is not None}
            if not values:
                return await self.get_user_by_id(user_id)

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
        self, user_data: UserCreate, hashed_password: str, role: str = "USER"
    ) -> Optional[UserResponse]:
        async with self.async_session() as session:
            try:
                stmt = (
                    insert(User)
                    .values(
                        email=user_data.email,
                        password=hashed_password,
                        full_name=user_data.full_name,
                        age=user_data.age,
                        region=user_data.region,
                        gender=user_data.gender,
                        marital_status=user_data.marital_status,
                        is_active=True,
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


db = Database()
