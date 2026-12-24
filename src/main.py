import logging
import os

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqladmin import Admin
from starlette.middleware.sessions import SessionMiddleware

from src.admin.auth import AdminAuth
from src.admin.views import (
    UserAdmin,
    ChatSessionAdmin,
    ChatMessageAdmin,
    BookAdmin,
    BookChunkAdmin,
    AdminUserAdmin,
)

from src.api.auth import router as auth_router

from src.db.models import (
    User,
    ChatSession,
    ChatMessage,
    Book,
    BookChunk,
)

from src.db.postgres import AsyncSessionLocal, sync_engine
from src.api.chat import router as chat_router
from src.api.quiz import router as quiz_router
from src.api.roadmap import router as roadmap_router
from src.api.statistics import router as statistics_router
from src.core.config import settings
from sqlalchemy import select

logging.basicConfig(level=logging.INFO)

# --------------------------------------------------
# FastAPI application
# --------------------------------------------------

SESSION_SECRET_KEY = settings.SESSION_SECRET_KEY
if len(SESSION_SECRET_KEY) < 32:
    raise RuntimeError("SESSION_SECRET_KEY .env faylida kamida 32 belgidan iborat bo‘lishi kerak")

app = FastAPI()

# --------------------------------------------------
# API routers
# --------------------------------------------------

app.include_router(auth_router)
app.include_router(chat_router)
app.include_router(quiz_router)
app.include_router(roadmap_router)
app.include_router(statistics_router)

# --------------------------------------------------
# Session middleware
# Admin va student session'lari shu middleware orqali
# boshqariladi. Mavjud cookie nomi saqlab qolindi.
# --------------------------------------------------

app.add_middleware(
    SessionMiddleware,
    secret_key=SESSION_SECRET_KEY,
    session_cookie="library_session",
    max_age=60 * 60 * 8,
    same_site="lax",
    https_only=os.getenv("COOKIE_HTTPS_ONLY", "false").lower() == "true",
)

# --------------------------------------------------
# Static files and templates
# --------------------------------------------------

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app.mount(
    "/static",
    StaticFiles(directory=os.path.join(BASE_DIR, "static")),
    name="static",
)

templates = Jinja2Templates(
    directory=os.path.join(BASE_DIR, "templates")
)

# --------------------------------------------------
# Page routes
# --------------------------------------------------

async def protected_page(request: Request, template_name: str, context: dict | None = None):
    user_id = request.session.get("user_id")
    if user_id is None:
        return RedirectResponse("/login", status_code=303)

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(User.id).where(User.id == user_id, User.is_active.is_(True))
        )
        if result.scalar_one_or_none() is None:
            request.session.clear()
            return RedirectResponse("/login", status_code=303)

    return templates.TemplateResponse(
        template_name,
        {"request": request, **(context or {})},
    )


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return await protected_page(request, "index.html")


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    if request.session.get("user_id"):
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(User.id).where(
                    User.id == request.session["user_id"],
                    User.is_active.is_(True),
                )
            )
            if result.scalar_one_or_none() is not None:
                return RedirectResponse("/", status_code=303)
            request.session.clear()
    return templates.TemplateResponse("login.html", {"request": request})


@app.get("/chat", response_class=HTMLResponse)
async def chat_page(request: Request):
    return await protected_page(request, "chat.html")


@app.get("/quiz", response_class=HTMLResponse)
async def quiz_page(request: Request):
    return await protected_page(request, "quiz.html")


@app.get("/roadmap", response_class=HTMLResponse)
async def roadmap_page(request: Request):
    return await protected_page(request, "roadmap.html")


@app.get("/statistics", response_class=HTMLResponse)
async def statistics_page(request: Request):
    return await protected_page(request, "statistics.html")


# --------------------------------------------------
# Admin panel authentication
# Bu qism ataylab saqlab qolindi.
# --------------------------------------------------

authentication_backend = AdminAuth(
    secret_key=SESSION_SECRET_KEY,
)

admin = Admin(
    app,
    sync_engine,
    authentication_backend=authentication_backend,
)

admin.add_view(UserAdmin)
admin.add_view(ChatSessionAdmin)
admin.add_view(ChatMessageAdmin)
admin.add_view(BookAdmin)
admin.add_view(BookChunkAdmin)
admin.add_view(AdminUserAdmin)

