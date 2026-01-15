from fastapi import FastAPI
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from api.routes import authentification, ping

app = FastAPI(title="Antifraud System", openapi_prefix="/api/v1")

app.include_router(authentification.router)
app.include_router(ping.router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
