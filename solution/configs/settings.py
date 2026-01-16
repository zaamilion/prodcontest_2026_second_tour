from pydantic_settings import BaseSettings
from dotenv import load_dotenv

load_dotenv()


class Settings(BaseSettings):
    ADMIN_EMAIL: str
    ADMIN_FULLNAME: str
    ADMIN_PASSWORD: str
    DB_HOST: str
    DB_PORT: str
    DB_NAME: str
    DB_USER: str
    DB_PASSWORD: str
    RANDOM_SECRET: str
    REDIS_HOST: str
    REDIS_PORT: str


settings = Settings()
