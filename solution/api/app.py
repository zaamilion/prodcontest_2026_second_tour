from fastapi import FastAPI
from db.database import db
from services.auth import auth_client
from configs.settings import settings
from api.routes import authentification, ping, users

app = FastAPI(
    title="Anti-fraud Service API",
    openapi_prefix="/api/v1",
    openapi_tags=[
        {"name": "Auth", "description": "Регистрация и авторизация"},
        {"name": "Users", "description": "Управление пользователями и профилями"},
        {
            "name": "Transactions",
            "description": "Транзакции (покупки), запуск антифрода",
        },
    ],
)

app.include_router(authentification.router)
app.include_router(ping.router)
app.include_router(users.router)


@app.on_event("startup")
async def startup():
    await db.create_tables()
    await auth_client.create_admin_if_not_exists()
