import os
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    PROJECT_NAME: str = "Library AI Studio"
    SESSION_SECRET_KEY: str = os.getenv("SESSION_SECRET_KEY", "")

settings = Settings()
