from fastapi import FastAPI
from db.database import db
from utils.auth import auth_client
from configs.settings import settings
from api.routes import authentification, ping

app = FastAPI(openapi_prefix="/api/v1")

app.include_router(authentification.router)
app.include_router(ping.router)


@app.on_event("startup")
async def startup():
    await db.create_tables()
    await auth_client.create_admin_if_not_exists()
