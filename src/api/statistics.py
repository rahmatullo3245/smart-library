from datetime import datetime

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.chat import get_current_student
from src.db.models import Book, ChatMessage, ChatSession, QuizAttempt
from src.db.postgres import get_db


router = APIRouter(prefix="/api/v1/statistics", tags=["Statistics"])


def _month_key(value: datetime) -> str:
    return f"{value.year:04d}-{value.month:02d}"


def _month_range(now: datetime) -> list[datetime]:
    months = []
    year, month = now.year, now.month
    for _ in range(6):
        months.append(datetime(year, month, 1))
        month -= 1
        if month == 0:
            month, year = 12, year - 1
    return list(reversed(months))


def _quiz_state(value):
    """Quiz records created by older versions stored questions as a list."""
    if isinstance(value, dict):
        return value
    if isinstance(value, list):
        return {"question_count": len(value)}
    return {}


def _answer_count(value) -> int:
    return len(value) if isinstance(value, list) else 0


@router.get("")
async def get_statistics(request: Request, db: AsyncSession = Depends(get_db)):
    student = await get_current_student(request, db)
    now = datetime.utcnow()
    months = _month_range(now)
    activity_start = months[0]
    activity_counts = {_month_key(month): 0 for month in months}

    chat_sessions = await db.scalar(
        select(func.count(ChatSession.id)).where(
            ChatSession.user_id == student.id,
            ChatSession.feature == "chat",
        )
    ) or 0
    chat_questions = await db.scalar(
        select(func.count(ChatMessage.id))
        .join(ChatSession, ChatSession.id == ChatMessage.session_id)
        .where(
            ChatSession.user_id == student.id,
            ChatSession.feature == "chat",
            ChatMessage.role == "user",
        )
    ) or 0

    quiz_rows_result = await db.execute(
        select(QuizAttempt, Book.title)
        .outerjoin(Book, Book.id == QuizAttempt.book_id)
        .where(QuizAttempt.user_id == student.id)
        .order_by(QuizAttempt.created_at.desc())
    )
    quiz_rows = quiz_rows_result.all()
    quiz_attempts = len(quiz_rows)
    completed_quizzes = sum(1 for attempt, _ in quiz_rows if attempt.status == "completed")
    quiz_answers = sum(_answer_count(attempt.user_answers) for attempt, _ in quiz_rows)
    recent_quizzes = []
    for attempt, title in quiz_rows[:6]:
        questions = _quiz_state(attempt.questions)
        recent_quizzes.append({
            "book_title": title or questions.get("book_title") or "",
            "answer_count": _answer_count(attempt.user_answers),
            "question_count": int(questions.get("question_count") or 0),
            "status": attempt.status,
            "created_at": attempt.created_at,
        })

    roadmap_result = await db.execute(
        select(ChatSession)
        .where(ChatSession.user_id == student.id, ChatSession.feature == "roadmap")
        .order_by(ChatSession.updated_at.desc())
    )
    roadmap_sessions = roadmap_result.scalars().all()
    roadmap_ids = [item.id for item in roadmap_sessions]
    latest_payloads = {}
    if roadmap_ids:
        payload_result = await db.execute(
            select(ChatMessage.session_id, ChatMessage.payload)
            .where(
                ChatMessage.session_id.in_(roadmap_ids),
                ChatMessage.role == "assistant",
                ChatMessage.payload.is_not(None),
            )
            .order_by(ChatMessage.id.desc())
        )
        for session_id, payload in payload_result.all():
            latest_payloads.setdefault(session_id, payload or {})

    roadmaps = []
    ready_roadmaps = 0
    for session in roadmap_sessions:
        payload = latest_payloads.get(session.id, {})
        status = payload.get("status", "in_progress")
        steps = payload.get("steps") or []
        direction = payload.get("direction") or session.title or ""
        if direction.startswith("Roadmap:"):
            direction = direction[len("Roadmap:"):].strip()
        if status == "ready":
            ready_roadmaps += 1
        if len(roadmaps) < 8:
            roadmaps.append({
                "direction": direction,
                "status": status,
                "step_count": len(steps),
                "updated_at": session.updated_at,
            })

    message_result = await db.execute(
        select(ChatMessage.created_at, ChatSession.feature)
        .join(ChatSession, ChatSession.id == ChatMessage.session_id)
        .where(
            ChatSession.user_id == student.id,
            ChatSession.feature.in_(["chat", "roadmap"]),
            ChatMessage.role == "user",
            ChatMessage.created_at >= activity_start,
        )
    )
    for created_at, _feature in message_result.all():
        key = _month_key(created_at)
        if key in activity_counts:
            activity_counts[key] += 1
    for attempt, _title in quiz_rows:
        if attempt.created_at and attempt.created_at >= activity_start:
            key = _month_key(attempt.created_at)
            if key in activity_counts:
                activity_counts[key] += 1

    return {
        "totals": {
            "chat_sessions": int(chat_sessions),
            "chat_questions": int(chat_questions),
            "quiz_attempts": quiz_attempts,
            "completed_quizzes": completed_quizzes,
            "quiz_answers": quiz_answers,
            "roadmaps": len(roadmap_sessions),
            "ready_roadmaps": ready_roadmaps,
        },
        "activity": [
            {"month": _month_key(month), "count": activity_counts[_month_key(month)]}
            for month in months
        ],
        "recent_quizzes": recent_quizzes,
        "roadmaps": roadmaps,
    }
