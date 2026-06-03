import os
import re
from datetime import datetime

from sqlalchemy import Column, Float, Integer, Text, create_engine, event, or_, text
from sqlalchemy.orm import DeclarativeBase, Session

from .seed_data import SUPPLIERS
from .models import Base, SearchHistory, Supplier

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///suppliers.db")

if DATABASE_URL.startswith("sqlitecloud://"):
    import sqlitecloud

    def _sqlitecloud_connect():
        conn = sqlitecloud.connect(DATABASE_URL)
        conn.create_function = lambda *a, **kw: None
        return conn

    engine = create_engine("sqlite+pysqlite:///:memory:", creator=_sqlitecloud_connect)
else:
    engine = create_engine(DATABASE_URL)

    @event.listens_for(engine, "connect")
    def _register_unicode_lower(dbapi_conn, _):
        dbapi_conn.create_function("lower", 1, lambda s: s.lower() if s else s)


def init_db(force: bool = False) -> None:
    """
    Инициализирует базу данных, создавая таблицы и заполняя начальными данными.
    """
    if force:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        if session.query(Supplier).count() == 0:
            session.add_all([Supplier(**s) for s in SUPPLIERS])
            session.commit()


_FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|replace|attach|detach|"
    r"pragma|vacuum|reindex|truncate)\b",
    re.IGNORECASE,
)

class UnsafeQueryError(ValueError):
    """Запрос не прошёл проверку безопасности."""

def _validate_select(sql: str) -> str:
    cleaned = sql.strip().rstrip(";").strip()
    if not cleaned:
        raise UnsafeQueryError("Пустой запрос")
    if ";" in cleaned:
        raise UnsafeQueryError("Допускается только один запрос")
    if not cleaned.lower().startswith(("select", "with")):
        raise UnsafeQueryError("Разрешены только SELECT-запросы")
    if _FORBIDDEN.search(cleaned):
        raise UnsafeQueryError("Запрос содержит запрещённые операции")
    return cleaned


def run_select(sql: str, max_rows: int = 50) -> list[dict]:
    """
    Выполняет SELECT-запрос к базе данных и возвращает результат в виде списка словарей.
    Args:
    - sql: строка с SQL-запросом. Должен быть безопасным SELECT-запросом.
    - max_rows: максимальное количество строк в результате (по умолчанию 50).
    Returns:
    - Список словарей, где ключи — названия колонок, а значения — соответствующие данные.
    """
    cleaned = _validate_select(sql)
    with engine.connect() as conn:
        result = conn.execute(text(cleaned))
        columns = list(result.keys())
        return [dict(zip(columns, row)) for row in result.fetchmany(max_rows)]


def save_search(query: str, sql: str | None, result_count: int) -> None:
    """
    Сохраняет поисковый запрос в историю.
    Args:
    - query: исходный вопрос пользователя.
    - sql: сгенерированный SQL-запрос (может быть None, если генерация не удалась).
    - result_count: количество найденных поставщиков.
    """
    with Session(engine) as session:
        session.add(SearchHistory(query=query, sql_query=sql, result_count=result_count))
        session.commit()


def save_suppliers(suppliers: list[dict]) -> tuple[int, int]:
    """Сохраняет список поставщиков, пропуская дубликаты по имени или сайту.

    Returns: (saved, skipped)
    """
    saved = skipped = 0
    with Session(engine) as session:
        for s in suppliers:
            name = (s.get("name") or "").strip()
            if not name:
                continue
            website = (s.get("website") or "").strip() or None
            conditions = [Supplier.name == name]
            if website:
                conditions.append(Supplier.website == website)
            if session.query(Supplier).filter(or_(*conditions)).first():
                skipped += 1
                continue
            moq = s.get("moq_kg")
            try:
                moq = int(moq) if moq is not None else None
            except (ValueError, TypeError):
                moq = None
            rat = s.get("rating")
            try:
                rat = float(rat) if rat is not None else None
            except (ValueError, TypeError):
                rat = None
            session.add(Supplier(
                name=name,
                category=s.get("category"),
                city=s.get("city"),
                region=s.get("region"),
                phone=s.get("phone"),
                email=s.get("email"),
                website=website,
                source=s.get("source"),
                moq_kg=moq,
                min_order_note=s.get("min_order_note"),
                price_note=s.get("price_note"),
                certificates=s.get("certificates"),
                delivery_terms=s.get("delivery_terms"),
                operating_region=s.get("operating_region"),
                rating=rat,
                notes=s.get("notes"),
            ))
            saved += 1
        session.commit()
    return saved, skipped


def get_recent_searches(limit: int = 10) -> list[dict]:
    """Возвращает список недавних поисковых запросов из истории.
    Args:
    - limit: максимальное количество записей для возврата (по умолчанию 10).
    Returns:
    - Список словарей с полями: id, query, result_count, created_at.
    """
    with Session(engine) as session:
        rows = (
            session.query(SearchHistory)
            .order_by(SearchHistory.id.desc())
            .limit(limit)
            .all()
        )
        return [
            {
                "id": r.id,
                "query": r.query,
                "result_count": r.result_count,
                "created_at": r.created_at,
            }
            for r in rows
        ]
