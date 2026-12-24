from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from src.core.security import verify_password
from src.db.models import User
from src.db.postgres import get_db


router = APIRouter(prefix="/auth", tags=["Authentication"])


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=72)

    @field_validator("password")
    @classmethod
    def validate_password_bytes(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Parol juda uzun.")
        return value


def _public_user(user: User) -> dict:
    return {"id": user.id, "username": user.username, "fullname": user.fullname}


@router.post("/login")
async def login(
    data: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    username = data.username.strip().lower()
    result = await db.execute(select(User).where(User.username == username))
    user = result.scalar_one_or_none()

    password_matches = False
    if user is not None and user.is_active and user.password_hash:
        try:
            password_matches = await run_in_threadpool(
                verify_password, data.password, user.password_hash
            )
        except (ValueError, TypeError):
            password_matches = False

    if not password_matches:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Login yoki parol noto‘g‘ri.",
        )

    request.session.clear()
    request.session["user_id"] = user.id
    return {"status": "success", "user": _public_user(user)}


@router.get("/me")
async def current_user(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    user_id = request.session.get("user_id")
    if user_id is None:
        raise HTTPException(status_code=401, detail="Tizimga kiring.")

    result = await db.execute(
        select(User).where(User.id == user_id, User.is_active.is_(True))
    )
    user = result.scalar_one_or_none()
    if user is None:
        request.session.clear()
        raise HTTPException(status_code=401, detail="Hisob faol emas.")

    return {"status": "success", "user": _public_user(user)}


@router.post("/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=status.HTTP_303_SEE_OTHER)
