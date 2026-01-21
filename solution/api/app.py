from fastapi import FastAPI, HTTPException, Depends, status, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from db.schemas import ValidationErrorResponse, FieldError
from db.database import db
from services.auth import auth_client
from configs.settings import settings
from api.routes import authentification, ping, users, fraud_rules, transactions
from datetime import timezone, datetime
import uuid
from utils import utils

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
    trace_id = str(uuid.uuid4())
    timestamp = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    # Получаем исходное тело запроса один раз
    try:
        body = await request.json()
    except:
        body = {}

    field_errors = []
    for error in exc.errors():
        field_path = ".".join(str(loc) for loc in error["loc"][1:])

        # Извлекаем rejectedValue из исходного тела запроса
        rejected_value = None
        try:
            # Разбиваем путь на части
            path_parts = error["loc"][1:]  # пропускаем "body"
            current = body
            for part in path_parts:
                if isinstance(current, dict) and part in current:
                    current = current[part]
                else:
                    current = None
                    break
            rejected_value = current
        except:
            rejected_value = None

        field_errors.append(
            FieldError(
                field=field_path, issue=error["msg"], rejectedValue=rejected_value
            )
        )
        field_errors = sorted(
            field_errors, key=lambda e: utils.error_priority({"field": e.field})
        )

    return JSONResponse(
        status_code=422,
        content=ValidationErrorResponse(
            traceId=trace_id,
            timestamp=timestamp,
            path=request.url.path,
            fieldErrors=field_errors,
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
