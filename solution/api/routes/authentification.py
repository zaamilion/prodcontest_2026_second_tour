from fastapi import APIRouter

router = APIRouter(prefix="/auth")


@router.get("/ping")
async def ping():
    return {"status": "ok"}
