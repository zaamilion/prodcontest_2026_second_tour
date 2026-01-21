from fastapi.responses import JSONResponse
from datetime import datetime, timezone


def datetime_to_iso(v):
    if v and v.tzinfo is None:
        v = v.replace(tzinfo=timezone.utc)
    return v.isoformat().replace("+00:00", "Z")


def DSL_VALIDATION_ERROR(request, errors):
    return JSONResponse(
        status_code=422,
        content={
            "code": "VALIDATION_FAILED",
            "path": request.url.path,
            "message": "Некоторые поля не прошли валидацию",
            "timestamp": datetime_to_iso(datetime.now()),
            "fieldErrors": errors,
        },
    )
