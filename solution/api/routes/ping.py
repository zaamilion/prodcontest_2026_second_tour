from fastapi import APIRouter

router = APIRouter(tags=["Auth"])


@router.get("/ping")
async def ping():
    return {"status": "ok"}
