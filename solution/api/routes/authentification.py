from fastapi import APIRouter
from utils.auth import auth_client
from db.schemas import UserCreate

router = APIRouter(prefix="/auth")


@router.get("/ping")
async def ping():
    return {"status": "ok"}


@router.post("/register", status_code=201)
async def register(user: UserCreate):
    return await auth_client.signup(user)


@router.post("/login")
async def login(email: str, password: str):
    return await auth_client.signin(email, password)
