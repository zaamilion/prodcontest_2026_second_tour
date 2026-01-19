from fastapi import FastAPI, HTTPException, Depends, status, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError

from db.database import db
from services.auth import auth_client
from configs.settings import settings
from api.routes import authentification, ping, users, fraud_rules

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
app.include_router(fraud_rules.router)


@app.on_event("startup")
async def startup():
    await db.create_tables()
    await auth_client.create_admin_if_not_exists()


@app.exception_handler(HTTPException)
async def custom_http_exception_handler(request: Request, exc: HTTPException):
    error_code_map = {
        400: "BAD_REQUEST",
        401: "UNAUTHORIZED",
        403: "FORBIDDEN",
        404: "NOT_FOUND",
        409: "CONFLICT",
        422: "VALIDATION_ERROR",
        423: "LOCKED",
        500: "Error",
    }
    code = error_code_map.get(exc.status_code, "ERROR")

    return JSONResponse(
        status_code=exc.status_code,
        content={"code": code, "path": request.url.path, "detail": exc.detail},
    )
