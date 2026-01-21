from fastapi import FastAPI, HTTPException, Depends, status, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from db.schemas import ValidationErrorResponse, FieldError
from db.database import db
from services.auth import auth_client
from configs.settings import settings
from api.routes import authentification, ping, users, fraud_rules, transactions
import datetime
from datetime import timezone
import uuid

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


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    # Генерируем traceId и timestamp
    trace_id = str(uuid.uuid4())
    timestamp = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    field_errors = []
    for error in exc.errors():
        # Извлекаем путь к полю
        field_path = ".".join(str(loc) for loc in error["loc"][1:])

        # Получаем rejectedValue из контекста
        rejected_value = None

        # Способ 1: из error["input"]
        if "input" in error:
            rejected_value = error["input"]
        # Способ 2: из error["ctx"]["input"] (для value_error)
        elif "ctx" in error and "input" in error["ctx"]:
            rejected_value = error["ctx"]["input"]
        # Способ 3: парсим из сообщения (крайний случай)
        elif "ctx" in error and "error" in error["ctx"]:
            # Для ошибок валидаторов с ValueError
            try:
                # Ищем исходные данные в контексте запроса
                body = await request.json()

                # Рекурсивно находим значение по пути
                def get_nested_value(obj, path_parts):
                    if not path_parts:
                        return obj
                    key = path_parts[0]
                    if isinstance(obj, dict) and key in obj:
                        return get_nested_value(obj[key], path_parts[1:])
                    return None

                path_parts = error["loc"][1:]  # пропускаем "body"
                rejected_value = get_nested_value(body, path_parts)
            except:
                rejected_value = None

        field_errors.append(
            FieldError(
                field=field_path, issue=error["msg"], rejectedValue=rejected_value
            )
        )

    return JSONResponse(
        status_code=422,
        content=ValidationErrorResponse(
            traceId=trace_id,
            timestamp=timestamp,
            path=request.url.path,  # Только путь, без домена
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
