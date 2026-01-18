from fastapi import APIRouter
from services.auth import auth_client
from db.schemas import UserCreate, LoginRequest

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/register", status_code=201)
async def register(user: UserCreate):
    return await auth_client.signup(user)


@router.post("/login")
async def login(credentials: LoginRequest):
    return await auth_client.signin(credentials.email, credentials.password)
