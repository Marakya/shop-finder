"""FastAPI-приложение сервиса поиска поставщиков.

Эндпоинты:
- GET  /api/health  — проверка живости
- POST /api/search  — вопрос → SQL → данные → ответ
- GET  /api/history — последние N поисков
"""

from dotenv import load_dotenv
from fastapi import FastAPI, Query
from pydantic import BaseModel

load_dotenv()

from .database.database import ( 
    UnsafeQueryError,
    get_recent_searches,
    init_db,
    run_select,
    save_search,
)
from .llm import compose_answer, nl_to_sql
from .schemas import SearchRequest, SearchResponse
from .web_search.routers.harvest import router as harvest_router

app = FastAPI(title="Поиск поставщиков продуктов питания")
app.include_router(harvest_router)

@app.on_event("startup")
async def _startup() -> None:
    init_db()


@app.get("/api/health")
async def health() -> dict:
    return {"status": "ok"}


@app.post("/api/search", response_model=SearchResponse)
async def search(req: SearchRequest) -> SearchResponse:
    question = (req.query or "").strip()
    if not question:
        return SearchResponse(query="", answer="Пустой запрос.", error="empty")

    # Шаг 1: вопрос → SQL
    try:
        sql = await nl_to_sql(question)
    except Exception as e:
        return SearchResponse(
            query=question,
            answer="Не удалось разобрать запрос. Попробуйте переформулировать.",
            error=f"nl_to_sql: {e}",
        )

    # Шаг 2: выполнение SQL (с проверкой безопасности)
    try:
        rows = run_select(sql)
    except UnsafeQueryError as e:
        save_search(question, sql, 0)
        return SearchResponse(
            query=question, sql=sql,
            answer="Сгенерированный запрос не прошёл проверку безопасности.",
            error=f"unsafe_sql: {e}",
        )
    except Exception as e:
        return SearchResponse(
            query=question, sql=sql,
            answer="Ошибка при выполнении запроса к базе.",
            error=f"db: {e}",
        )

    # Записываем поиск в историю
    save_search(question, sql, len(rows))

    # Шаг 3: строки → текстовый ответ с рекомендацией
    try:
        answer = await compose_answer(question, rows)
    except Exception as e:
        answer = "Нашёл поставщиков (см. таблицу ниже), но не удалось сформировать текстовый ответ."
        return SearchResponse(
            query=question, sql=sql, rows=rows, answer=answer,
            error=f"compose_answer: {e}",
        )

    return SearchResponse(query=question, sql=sql, rows=rows, answer=answer)


@app.get("/api/history")
async def history(limit: int = Query(default=10, ge=1, le=100)) -> list[dict]:
    return get_recent_searches(limit)


