from fastapi import FastAPI, HTTPException, Depends, status, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from db.schemas import ValidationErrorResponse, FieldError
from db.database import db
from services.auth import auth_client
from configs.settings import settings
from api.routes import authentification, ping, users, fraud_rules, transactions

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
app.include_router(transactions.router)


@app.on_event("startup")
async def startup():
    await db.create_tables()
    await auth_client.create_admin_if_not_exists()


# main.py
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    field_errors = []
    for error in exc.errors():
        # Извлекаем путь к полю
        field_path = ".".join(str(loc) for loc in error["loc"][1:])

        # Получаем rejectedValue
        rejected_value = None
        if "input" in error:
            rejected_value = error["input"]
        elif "ctx" in error and "input" in error["ctx"]:
            rejected_value = error["ctx"]["input"]

        field_errors.append(
            FieldError(
                field=field_path, issue=error["msg"], rejectedValue=rejected_value
            )
        )

    return JSONResponse(
        status_code=422,
        content=ValidationErrorResponse(
            fieldErrors=field_errors, path=str(request.url)
        ).dict(),
    )


@app.exception_handler(HTTPException)
async def custom_http_exception_handler(request: Request, exc: HTTPException):
    status_code = exc.status_code
    detail = exc.detail
    if status_code == 422:
        detail = "VALIDATION_FAILED"
    details_map = {
        "BAD_REQUEST": "невалидный JSON, неподдерживаемый Content-Type",
        "VALIDATION_FAILED": "поля не прошли валидацию",
        "UNAUTHORIZED": "невалидные данные для входа",
        "FORBIDDEN": "недостаточно прав или доступ к чужому ресурсу",
        "NOT_FOUND": "ресурс не найден",
        "EMAIL_ALREADY_EXISTS": "email уже занят",
        "USER_INACTIVE": "пользователь деактивирован",
        "RULE_NAME_ALREADY_EXISTS": "правило с таким именем уже существует",
        "INTERNAL_SERVER_ERROR": "внутренняя ошибка сервера",
    }
    code = detail
    detail = details_map.get(code, "Unknown error")
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": code, "path": request.url.path, "detail": detail},
    )
