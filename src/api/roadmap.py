import logging
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.chat import get_current_student
from src.db.models import ChatMessage, ChatSession
from src.db.postgres import get_db
from src.services.roadmap_service import build_roadmap

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/roadmap", tags=["Roadmap"])


class RoadmapRequest(BaseModel):
    goal: str | None = Field(default=None, min_length=2, max_length=500)
    answer: str | None = Field(default=None, min_length=1, max_length=1200)
    source_chat_session_id: uuid.UUID | None = None
    roadmap_session_id: uuid.UUID | None = None


async def _source_history(db: AsyncSession, session_id: uuid.UUID | None) -> list[dict[str, str]]:
    if session_id is None:
        return []
    result = await db.execute(
        select(ChatMessage.role, ChatMessage.content)
        .where(ChatMessage.session_id == session_id, ChatMessage.role == "user")
        .order_by(ChatMessage.id.desc()).limit(12)
    )
    return [{"role": role, "content": content[:1800]} for role, content in reversed(result.all())]


async def _run(db: AsyncSession, session: ChatSession, goal: str, history: list[dict[str, str]], answers: list[dict[str, str]]):
    payload = await build_roadmap(
        db, goal=goal, chat_history=history, clarification_answers=answers,
        allow_history_context=session.context_session_id is not None,
    )
    content = payload.get("question") or payload.get("message") or f"{payload.get('direction', 'Roadmap')}: {payload.get('status', '')}"
    db.add(ChatMessage(session_id=session.id, role="assistant", content=content, payload=payload))
    session.updated_at = datetime.utcnow()
    await db.commit()
    payload["roadmap_session_id"] = str(session.id)
    return payload


@router.post("")
async def create_roadmap(data: RoadmapRequest, request: Request, db: AsyncSession = Depends(get_db)):
    student = await get_current_student(request, db)
    try:
        if data.roadmap_session_id is None:
            if not data.goal:
                raise HTTPException(status_code=422, detail="Yangi roadmap uchun goal yuboring")
            if data.source_chat_session_id is not None:
                result = await db.execute(select(ChatSession).where(
                    ChatSession.id == data.source_chat_session_id,
                    ChatSession.user_id == student.id,
                    ChatSession.feature == "chat",
                ))
                if result.scalar_one_or_none() is None:
                    raise HTTPException(status_code=404, detail="Tanlangan chat topilmadi")
            session = ChatSession(
                user_id=student.id, feature="roadmap", context_session_id=data.source_chat_session_id,
                title=f"Roadmap: {data.goal.strip()[:220]}",
            )
            db.add(session)
            await db.flush()
            goal = data.goal.strip()
            db.add(ChatMessage(session_id=session.id, role="user", content=goal))
            await db.commit()
            return await _run(db, session, goal, await _source_history(db, session.context_session_id), [])

        result = await db.execute(select(ChatSession).where(
            ChatSession.id == data.roadmap_session_id,
            ChatSession.user_id == student.id,
            ChatSession.feature == "roadmap",
        ))
        session = result.scalar_one_or_none()
        if session is None:
            raise HTTPException(status_code=404, detail="Roadmap suhbati topilmadi")
        if data.source_chat_session_id and data.source_chat_session_id != session.context_session_id:
            raise HTTPException(status_code=409, detail="Roadmap konteksti o‘zgartirilmaydi")
        if not data.answer:
            raise HTTPException(status_code=422, detail="Davom ettirish uchun answer yuboring")
        result = await db.execute(select(ChatMessage).where(ChatMessage.session_id == session.id).order_by(ChatMessage.id.asc()))
        messages = result.scalars().all()
        if messages and messages[-1].role == "assistant" and (messages[-1].payload or {}).get("status") in {"ready", "no_books"}:
            raise HTTPException(status_code=409, detail="Bu roadmap yakunlangan")
        goal_message = next((m for m in messages if m.role == "user"), None)
        if goal_message is None:
            raise HTTPException(status_code=409, detail="Roadmap maqsadi saqlanmagan")
        answers = [{"role": m.role, "content": m.content} for m in messages if m.id != goal_message.id and m.role in {"user", "assistant"}]
        db.add(ChatMessage(session_id=session.id, role="user", content=data.answer.strip()))
        await db.commit()
        answers.append({"role": "user", "content": data.answer.strip()})
        return await _run(db, session, goal_message.content, await _source_history(db, session.context_session_id), answers)
    except HTTPException:
        raise
    except Exception as exc:
        await db.rollback()
        logger.exception("Roadmap tuzilmadi: user_id=%s", student.id)
        raise HTTPException(status_code=502, detail="Roadmap tayyorlashda xatolik bo‘ldi. Birozdan so‘ng qayta urinib ko‘ring.") from exc


@router.get("/sessions")
async def list_roadmap_sessions(request: Request, db: AsyncSession = Depends(get_db)):
    student = await get_current_student(request, db)
    result = await db.execute(select(ChatSession).where(
        ChatSession.user_id == student.id, ChatSession.feature == "roadmap"
    ).order_by(ChatSession.updated_at.desc()))
    return [{"id": str(x.id), "title": x.title, "context_session_id": str(x.context_session_id) if x.context_session_id else None,
             "created_at": x.created_at, "updated_at": x.updated_at} for x in result.scalars().all()]


@router.get("/sessions/{session_id}/messages")
async def list_roadmap_messages(session_id: uuid.UUID, request: Request, db: AsyncSession = Depends(get_db)):
    student = await get_current_student(request, db)
    result = await db.execute(select(ChatSession).where(
        ChatSession.id == session_id, ChatSession.user_id == student.id, ChatSession.feature == "roadmap"
    ))
    session = result.scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=404, detail="Roadmap suhbati topilmadi")
    result = await db.execute(select(ChatMessage).where(ChatMessage.session_id == session.id).order_by(ChatMessage.id.asc()))
    return [{"id": x.id, "role": x.role, "content": x.content, "payload": x.payload, "created_at": x.created_at} for x in result.scalars().all()]
