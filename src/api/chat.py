import logging
import os
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.ollama_client import embed_texts, generate_answer
from src.db.models import Book, BookChunk, ChatMessage, ChatSession, User
from src.db.postgres import get_db


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/chat", tags=["Chat"])

TOP_CANDIDATES = 15
MAX_SOURCES = 5
HISTORY_MESSAGES = 8
MIN_SOURCE_SIMILARITY = float(os.getenv("RAG_MIN_SIMILARITY", "0.25"))


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=5000)
    session_id: uuid.UUID | None = None


class SourceResponse(BaseModel):
    book_id: int
    title: str
    author: str | None = None
    page_number: int | None = None
    similarity: float
    excerpt: str


class ChatResponse(BaseModel):
    session_id: uuid.UUID
    message_id: int
    message: str
    status: str
    sources: list[SourceResponse]


async def get_current_student(request: Request, db: AsyncSession) -> User:
    student_id = request.session.get("user_id")
    if student_id is None:
        raise HTTPException(status_code=401, detail="Avval tizimga kiring")

    result = await db.execute(
        select(User).where(User.id == student_id, User.is_active.is_(True))
    )
    student = result.scalar_one_or_none()
    if student is None:
        request.session.clear()
        raise HTTPException(status_code=401, detail="Talaba topilmadi yoki faol emas")
    return student


async def retrieve_sources(db: AsyncSession, question: str) -> list[dict]:
    query_vector = (await embed_texts([question]))[0]
    distance = BookChunk.embedding.cosine_distance(query_vector).label("distance")
    result = await db.execute(
        select(BookChunk, Book, distance)
        .join(Book, Book.id == BookChunk.book_id)
        .where(
            Book.status == "completed",
            BookChunk.embedding.is_not(None),
        )
        .order_by(distance)
        .limit(TOP_CANDIDATES)
    )

    sources = []
    seen_pages = set()
    for chunk, book, raw_distance in result.all():
        similarity = max(0.0, min(1.0, 1.0 - float(raw_distance)))
        if similarity < MIN_SOURCE_SIMILARITY:
            continue
        page_key = (book.id, chunk.page_number)
        if page_key in seen_pages:
            continue
        seen_pages.add(page_key)
        sources.append({
            "book_id": book.id,
            "title": book.title,
            "author": book.author,
            "page_number": chunk.page_number,
            "similarity": round(similarity, 4),
            "excerpt": chunk.content,
        })
        if len(sources) == MAX_SOURCES:
            break
    return sources


def build_prompt(question: str, sources: list[dict]) -> str:
    references = []
    for index, source in enumerate(sources, start=1):
        page = f", саҳ. {source['page_number']}" if source["page_number"] else ""
        author = f"; муаллиф: {source['author']}" if source["author"] else ""
        references.append(
            f"[{index}] {source['title']}{author}{page}\n{source['excerpt']}"
        )
    context = "\n\n".join(references)
    return (
        f"САВОЛИ ДОНИШҶӮ:\n{question}\n\n"
        f"МАНБАЪҲОИ КИТОБХОНА:\n{context}\n\n"
        "Ба савол бо забони худи савол ҷавоб деҳ. Танҳо ба маълумоти манбаъҳои боло такя кун; "
        "маълумоти берун аз онҳо ё рақамҳои сохта илова накун. Барои ҳар даъвои муҳим "
        "манбаъро бо рақами он, мисли [1], нишон деҳ. Агар манбаъҳо ҷавобро пурра "
        "тасдиқ накунанд, маҳдудиятро ошкоро фаҳмон."
    )


@router.post("", response_model=ChatResponse)
async def send_message(
    data: ChatRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    student = await get_current_student(request, db)
    message_text = data.message.strip()
    if not message_text:
        raise HTTPException(status_code=422, detail="Xabar bo'sh bo'lmasligi kerak")

    if data.session_id is not None:
        result = await db.execute(
            select(ChatSession).where(
                ChatSession.id == data.session_id,
                ChatSession.user_id == student.id,
                ChatSession.feature == "chat",
            )
        )
        chat_session = result.scalar_one_or_none()
        if chat_session is None:
            raise HTTPException(status_code=404, detail="Suhbat topilmadi")
    else:
        chat_session = ChatSession(user_id=student.id, feature="chat", title=message_text[:80])
        db.add(chat_session)
        await db.flush()

    user_message = ChatMessage(
        session_id=chat_session.id,
        role="user",
        content=message_text,
    )
    db.add(user_message)
    chat_session.updated_at = datetime.utcnow()
    try:
        await db.commit()
        await db.refresh(user_message)
    except Exception as exc:
        await db.rollback()
        logger.exception("Chat savolini saqlash muvaffaqiyatsiz")
        raise HTTPException(status_code=500, detail="Xabarni bazaga saqlashda xatolik") from exc

    try:
        sources = await retrieve_sources(db, message_text)
        if not sources:
            answer = (
                "Kutubxona kitoblaridan savolingizga mos manba topilmadi. "
                "Savolni boshqacha ifodalab ko‘ring."
            )
            status = "no_sources"
        else:
            history_result = await db.execute(
                select(ChatMessage)
                .where(
                    ChatMessage.session_id == chat_session.id,
                    ChatMessage.id < user_message.id,
                )
                .order_by(ChatMessage.id.desc())
                .limit(HISTORY_MESSAGES)
            )
            history = list(reversed(history_result.scalars().all()))
            messages = [{
                "role": "system",
                "content": (
                    "Ту китобхонаи донишгоҳӣ ҳастӣ. Ҷавобҳо бояд боэҳтиром, фаҳмо ва "
                    "ба манбаъҳои пешниҳодшуда такя кунанд. Агар маълумот нокифоя бошад, "
                    "инро равшан бигӯ."
                ),
            }]
            messages.extend({"role": item.role, "content": item.content} for item in history)
            messages.append({"role": "user", "content": build_prompt(message_text, sources)})
            answer = await generate_answer(messages)
            status = "answered"

        assistant_message = ChatMessage(
            session_id=chat_session.id,
            role="assistant",
            content=answer,
        )
        db.add(assistant_message)
        chat_session.updated_at = datetime.utcnow()
        await db.commit()
        await db.refresh(assistant_message)
    except HTTPException:
        raise
    except Exception as exc:
        await db.rollback()
        logger.exception("Chat RAG/LLM javobini tayyorlash muvaffaqiyatsiz")
        raise HTTPException(
            status_code=502,
            detail="AI xizmati javob bera olmadi. Savolingiz suhbat tarixida saqlandi.",
        ) from exc

    return ChatResponse(
        session_id=chat_session.id,
        message_id=assistant_message.id,
        message=answer,
        status=status,
        sources=[SourceResponse(**source) for source in sources],
    )


@router.get("/sessions")
async def list_sessions(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    student = await get_current_student(request, db)
    result = await db.execute(
        select(ChatSession)
        .where(ChatSession.user_id == student.id, ChatSession.feature == "chat")
        .order_by(ChatSession.updated_at.desc())
    )
    return [
        {
            "id": str(item.id),
            "title": item.title,
            "created_at": item.created_at,
            "updated_at": item.updated_at,
        }
        for item in result.scalars().all()
    ]


@router.get("/{session_id}/messages")
async def list_messages(
    session_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    student = await get_current_student(request, db)
    result = await db.execute(
        select(ChatSession).where(
            ChatSession.id == session_id,
            ChatSession.user_id == student.id,
            ChatSession.feature == "chat",
        )
    )
    chat_session = result.scalar_one_or_none()
    if chat_session is None:
        raise HTTPException(status_code=404, detail="Suhbat topilmadi")

    result = await db.execute(
        select(ChatMessage)
        .where(ChatMessage.session_id == chat_session.id)
        .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
    )
    return [
        {
            "id": item.id,
            "role": item.role,
            "content": item.content,
            "created_at": item.created_at,
        }
        for item in result.scalars().all()
    ]
