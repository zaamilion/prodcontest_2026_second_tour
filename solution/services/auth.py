# ./backend/authentication/auth.py
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from typing import Optional, Annotated, Union

from datetime import timedelta, timezone, datetime
import jwt
from passlib.context import CryptContext
from jose import JWTError, jwt as jose_jwt

from db.database import Database, db
from db.schemas import UserCreate, UserResponse, UserCreateByAdmin
from configs.settings import settings

# Настройка хэширования паролей
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

security = HTTPBearer()


class UserAuth:
    def __init__(self, db: Database):
        self.db = db

    def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        return pwd_context.verify(plain_password, hashed_password)

    def get_password_hash(self, password: str) -> str:
        return pwd_context.hash(password)

    def decode_access_token(self, access_token: str) -> dict:
        try:
            data = jwt.decode(
                access_token, settings.RANDOM_SECRET, algorithms=["HS256"]
            )
            exp_timestamp = data["exp"]
            if datetime.fromtimestamp(exp_timestamp, tz=timezone.utc) < datetime.now(
                timezone.utc
            ):
                raise HTTPException(
                    status.HTTP_401_UNAUTHORIZED, detail="Access token expired"
                )
            return data
        except jwt.exceptions.DecodeError:
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED, detail="Invalid access token"
            )

    async def encode_access_token(
        self, user_id: str, role: str, expires_delta: timedelta
    ) -> str:
        iat = datetime.now(timezone.utc)
        expire = iat + expires_delta
        to_encode = {
            "sub": user_id,
            "role": role,
            "exp": expire,
            "iat": iat,
            "type": "access",
        }
        return jwt.encode(to_encode, settings.RANDOM_SECRET, algorithm="HS256")

    async def create_access_token(self, user: UserResponse):
        access_token_expires = timedelta(minutes=60)
        access_token = await self.encode_access_token(
            user_id=user.id, role=user.role, expires_delta=access_token_expires
        )
        return {
            "accessToken": access_token,
            "expiresIn": int(access_token_expires.total_seconds()),
            "user": user.model_dump(),
        }

    async def create_user(
        self, user_data: Union[UserCreate, UserCreateByAdmin], role="USER"
    ) -> dict:
        # Проверка существования email
        existing = await self.db.get_user_by_email(user_data.email)
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="Email already registered"
            )

        # Хэшируем пароль
        hashed_password = self.get_password_hash(user_data.password)

        # Создаём пользователя (роль по умолчанию — USER)
        new_user = await self.db.create_user_with_role(
            user_data=user_data, hashed_password=hashed_password, role=role
        )
        if not new_user:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to create user",
            )
        return new_user

    async def signup(
        self, user_data: Union[UserCreate, UserCreateByAdmin], role="USER"
    ) -> dict:
        user = await self.create_user(user_data, role)
        response = await self.create_access_token(user)
        return response

    async def signin(self, email: str, password: str) -> dict:
        user = await self.db.get_user_by_email(email)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect email or password",
            )
        if not user.isActive:
            raise HTTPException(
                status_code=status.HTTP_423_LOCKED, detail="User account is deactivated"
            )
        user_password_hash = await self.db.get_user_password_hash(user.id)
        if not self.verify_password(password, user_password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect email or password",
            )
        response = await self.create_access_token(user)
        return response

    async def create_admin_if_not_exists(self):
        """Вызывается при старте приложения"""
        admin = await self.db.get_user_by_email(settings.ADMIN_EMAIL)
        if not admin:
            admin_data = UserCreate(
                email=settings.ADMIN_EMAIL,
                password=settings.ADMIN_PASSWORD,
                fullName=settings.ADMIN_FULLNAME,
                age=30,
                region="ADMIN",
                gender="MALE",
                maritalStatus="SINGLE",
            )
            hashed_password = self.get_password_hash(admin_data.password)
            await self.db.create_user_with_role(
                user_data=admin_data, hashed_password=hashed_password, role="ADMIN"
            )

    async def get_current_user(
        self,
        credentials: HTTPAuthorizationCredentials = Depends(security),
    ):

        try:
            token = credentials.credentials
            payload = self.decode_access_token(token)
            user_id: str = payload.get("sub")
            if user_id is None:
                raise HTTPException(
                    status_code=401, detail="Invalid token, user_id is None"
                )
            return await db.get_user_by_id(user_id)
        except Exception as e:
            raise HTTPException(status_code=401, detail=f"Exception: {e}")


auth_client = UserAuth(db)
