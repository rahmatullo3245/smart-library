import logging
import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.chat import get_current_student
from src.core.ollama_client import embed_texts
from src.db.models import Book, BookChunk, QuizAttempt
from src.db.postgres import get_db
from src.services.quiz_service import (
    evaluate_answer_and_continue,
    generate_closing_feedback,
    generate_first_question,
)


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/quiz", tags=["Quiz"])


class QuizStartRequest(BaseModel):
    book_id: int = Field(gt=0)
    question_count: int = Field(default=5, ge=3, le=8)
    language: Literal["uz", "tg", "ru", "en"] = "uz"


class QuizAnswerRequest(BaseModel):
    answer: str = Field(min_length=1, max_length=10000)


class SourceResponse(BaseModel):
    title: str
    page_number: int | None = None
    excerpt: str


class QuizStartResponse(BaseModel):
    quiz_id: uuid.UUID
    book_title: str
    question_number: int
    total_questions: int
    question: str
    sources: list[SourceResponse]


class QuizAnswerResponse(BaseModel):
    quiz_id: uuid.UUID
    reply: str
    next_question: str | None = None
    question_number: int
    total_questions: int
    finished: bool
    understanding_level: str | None = None
    sources: list[SourceResponse]


def _search_filters(search: str):
    if not search:
        return []
    like = f"%{search}%"
    return [or_(
        Book.title.ilike(like),
        select(BookChunk.id)
        .where(BookChunk.book_id == Book.id, BookChunk.content.ilike(like))
        .exists(),
    )]


def _public_source(book: Book, chunk: dict) -> dict:
    return {
        "title": book.title,
        "page_number": chunk.get("page_number"),
        "excerpt": chunk.get("content", "")[:700],
    }


@router.get("/books")
async def list_quiz_books(
    request: Request,
    q: str = Query(default="", max_length=200),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
):
    await get_current_student(request, db)
    filters = [Book.status == "completed", Book.total_chunks > 0]
    search = q.strip()
    # Search-first UX: never send the complete catalog to the browser.
    if not search:
        return {"items": [], "total": 0, "page": page, "page_size": page_size, "has_more": False}
    filters.extend(_search_filters(search))

    total = await db.scalar(select(func.count(Book.id)).where(*filters)) or 0
    result = await db.execute(
        select(Book.id, Book.title, Book.total_pages, Book.total_chunks)
        .where(*filters)
        .order_by(Book.title.asc(), Book.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return {
        "items": [
            {
                "id": row.id,
                "title": row.title,
                "total_pages": row.total_pages,
                "total_chunks": row.total_chunks,
            }
            for row in result.all()
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
        "has_more": page * page_size < total,
    }


@router.post("/start", response_model=QuizStartResponse)
async def start_quiz(
    data: QuizStartRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    student = await get_current_student(request, db)
    result = await db.execute(
        select(Book).where(Book.id == data.book_id, Book.status == "completed")
    )
    book = result.scalar_one_or_none()
    if book is None:
        raise HTTPException(status_code=404, detail="Китоб ёфт нашуд")

    result = await db.execute(
        select(BookChunk.page_number, BookChunk.content)
        .where(BookChunk.book_id == book.id)
        .order_by(func.random())
        .limit(12)
    )
    excerpts = [
        {"page_number": row.page_number, "content": row.content}
        for row in result.all()
    ]
    if not excerpts:
        raise HTTPException(status_code=422, detail="Китоб матни тест учун етарли эмас")

    try:
        generated = await generate_first_question(
            book_title=book.title,
            excerpts=excerpts,
            language=data.language,
        )
    except Exception as exc:
        logger.exception("AI quiz suhbatining birinchi savolini tuza olmadi")
        raise HTTPException(
            status_code=502,
            detail="AI савол тайёрлай олмади. Қайта уриниб кўринг.",
        ) from exc

    source = excerpts[generated["source_ref"] - 1]
    source_view = _public_source(book, source)
    attempt = QuizAttempt(
        user_id=student.id,
        book_id=book.id,
        questions={
            "book_title": book.title,
            "question_count": data.question_count,
            "language": data.language,
            "asked_count": 1,
            "current_question": generated["question"],
            "turns": [{"role": "assistant", "content": generated["question"]}],
        },
        user_answers=[],
        status="in_progress",
    )
    db.add(attempt)
    try:
        await db.commit()
        await db.refresh(attempt)
    except Exception as exc:
        await db.rollback()
        logger.exception("Quiz urinishini saqlash muvaffaqiyatsiz")
        raise HTTPException(status_code=500, detail="Суҳбатни сақлашда хато юз берди") from exc

    return QuizStartResponse(
        quiz_id=attempt.id,
        book_title=book.title,
        question_number=1,
        total_questions=data.question_count,
        question=generated["question"],
        sources=[SourceResponse(**source_view)],
    )


@router.post("/{quiz_id}/answer", response_model=QuizAnswerResponse)
async def answer_quiz_question(
    quiz_id: uuid.UUID,
    data: QuizAnswerRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    student = await get_current_student(request, db)
    result = await db.execute(
        select(QuizAttempt).where(
            QuizAttempt.id == quiz_id,
            QuizAttempt.user_id == student.id,
        )
    )
    attempt = result.scalar_one_or_none()
    if attempt is None:
        raise HTTPException(status_code=404, detail="Суҳбатли тест ёфт нашуд")
    if attempt.status != "in_progress":
        raise HTTPException(status_code=409, detail="Бу суҳбат аллақачон якунланган")

    answer = data.answer.strip()
    if not answer:
        raise HTTPException(status_code=422, detail="Жавоб бўш бўлмаслиги керак")

    state = dict(attempt.questions)
    current_question = state["current_question"]
    question_number = int(state["asked_count"])
    question_count = int(state["question_count"])
    vector = (await embed_texts([f"{current_question}\n{answer}"]))[0]
    distance = BookChunk.embedding.cosine_distance(vector).label("distance")
    result = await db.execute(
        select(BookChunk.page_number, BookChunk.content, distance)
        .where(
            BookChunk.book_id == attempt.book_id,
            BookChunk.embedding.is_not(None),
        )
        .order_by(distance)
        .limit(12)
    )
    rows = result.all()
    evidence = []
    seen_pages = set()
    for row in rows:
        key = row.page_number
        if key in seen_pages:
            continue
        seen_pages.add(key)
        evidence.append({"page_number": row.page_number, "content": row.content})
        if len(evidence) == 6:
            break
    if not evidence:
        raise HTTPException(status_code=422, detail="Китобдан таҳлил қилиш учун матн топилмади")

    book = await db.get(Book, attempt.book_id)
    if book is None:
        raise HTTPException(status_code=404, detail="Китоб топилмади")
    try:
        analysis = await evaluate_answer_and_continue(
            book_title=book.title,
            current_question=current_question,
            learner_answer=answer,
            history=state.get("turns", []),
            evidence=evidence,
            question_number=question_number,
            question_count=question_count,
            learner_language=state.get("language", "uz"),
        )
    except Exception as exc:
        logger.exception("AI quiz javobini tahlil qila olmadi")
        raise HTTPException(
            status_code=502,
            detail="AI жавобни таҳлил қила олмади. Жавобни қайта юборинг.",
        ) from exc

    is_finished = question_number >= question_count
    reply = analysis["final_feedback"] if is_finished else analysis["feedback"]
    turns = list(state.get("turns", []))
    turns.append({"role": "user", "content": answer})
    if is_finished:
        turns.append({"role": "assistant", "content": reply})
        state["finished"] = True
        attempt.status = "completed"
        attempt.completed_at = datetime.utcnow()
    else:
        turns.append({
            "role": "assistant",
            "content": f"{analysis['feedback']}\n\n{analysis['next_question']}",
        })
        state["current_question"] = analysis["next_question"]
        state["asked_count"] = question_number + 1

    state["turns"] = turns
    attempt.questions = state
    answers = list(attempt.user_answers or [])
    answers.append(answer)
    attempt.user_answers = answers
    result_sources = evidence
    if not is_finished:
        result_sources = [evidence[analysis["next_source_ref"] - 1]]
    try:
        await db.commit()
    except Exception as exc:
        await db.rollback()
        logger.exception("Quiz suhbatini saqlash muvaffaqiyatsiz")
        raise HTTPException(status_code=500, detail="Жавобни сақлашда хато юз берди") from exc

    return QuizAnswerResponse(
        quiz_id=attempt.id,
        reply=reply,
        next_question=None if is_finished else analysis["next_question"],
        question_number=question_number,
        total_questions=question_count,
        finished=is_finished,
        understanding_level=analysis.get("understanding_level") if is_finished else None,
        sources=[SourceResponse(**_public_source(book, chunk)) for chunk in result_sources],
    )


@router.post("/{quiz_id}/finish", response_model=QuizAnswerResponse)
async def finish_quiz(
    quiz_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    student = await get_current_student(request, db)
    result = await db.execute(
        select(QuizAttempt).where(
            QuizAttempt.id == quiz_id,
            QuizAttempt.user_id == student.id,
        )
    )
    attempt = result.scalar_one_or_none()
    if attempt is None:
        raise HTTPException(status_code=404, detail="Суҳбатли тест ёфт нашуд")
    if attempt.status != "in_progress":
        raise HTTPException(status_code=409, detail="Бу суҳбат аллақачон якунланган")

    state = dict(attempt.questions)
    turns = list(state.get("turns", []))
    answers = [turn["content"] for turn in turns if turn.get("role") == "user"]
    book = await db.get(Book, attempt.book_id)
    if book is None:
        raise HTTPException(status_code=404, detail="Китоб топилмади")

    evidence = []
    if answers:
        search_text = "\n".join(answers[-8:])
        vector = (await embed_texts([search_text]))[0]
        distance = BookChunk.embedding.cosine_distance(vector).label("distance")
        result = await db.execute(
            select(BookChunk.page_number, BookChunk.content, distance)
            .where(BookChunk.book_id == book.id, BookChunk.embedding.is_not(None))
            .order_by(distance)
            .limit(12)
        )
        seen_pages = set()
        for row in result.all():
            if row.page_number in seen_pages:
                continue
            seen_pages.add(row.page_number)
            evidence.append({"page_number": row.page_number, "content": row.content})
            if len(evidence) == 6:
                break

    try:
        feedback = await generate_closing_feedback(
            book_title=book.title,
            history=turns,
            evidence=evidence,
            learner_language=state.get("language", "uz"),
        )
    except Exception as exc:
        logger.exception("AI quiz suhbatini yakunlay olmadi")
        raise HTTPException(
            status_code=502,
            detail="AI yakuniy xulosani tayyorlay olmadi. Qayta urinib ko‘ring.",
        ) from exc

    turns.append({"role": "assistant", "content": feedback})
    state["turns"] = turns
    state["finished"] = True
    attempt.questions = state
    attempt.status = "completed"
    attempt.completed_at = datetime.utcnow()
    try:
        await db.commit()
    except Exception as exc:
        await db.rollback()
        logger.exception("Quizni yakunlash saqlanmadi")
        raise HTTPException(status_code=500, detail="Суҳбатни якунлашда хато юз берди") from exc

    return QuizAnswerResponse(
        quiz_id=attempt.id,
        reply=feedback,
        next_question=None,
        question_number=int(state.get("asked_count", 1)),
        total_questions=int(state.get("question_count", 5)),
        finished=True,
        sources=[SourceResponse(**_public_source(book, chunk)) for chunk in evidence],
    )
