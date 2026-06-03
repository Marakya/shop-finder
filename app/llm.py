import json
import os

from openai import AsyncOpenAI
from .prompts import ANSWER_SYSTEM, SCHEMA_DESCRIPTION, SQL_SYSTEM


_client: AsyncOpenAI | None = None


def _get_client() -> AsyncOpenAI:
    """
    Инициализирует и возвращает клиент для общения с OpenRouter.
    Использует глобальную переменную _client для хранения экземпляра клиента.
    Если клиент уже создан, возвращает его. Иначе — создаёт новый экземпляр
    с базовым URL и API-ключом из переменных окружения.
    """
    global _client
    if _client is None:
        _client = AsyncOpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=os.getenv("OPENROUTER_API_KEY", ""),
        )
    return _client


def _model() -> str:
    """
    Возвращает название модели для генерации
    """
    return os.getenv("OPENROUTER_MODEL", "nvidia/nemotron-3-super-120b-a12b:free")



async def nl_to_sql(question: str) -> str:
    """
    Генерирует SQL-запрос на основе вопроса пользователя.
    Отправляет запрос к модели с системным промптом SQL_SYSTEM и пользовательским
    сообщением, содержащим вопрос. Ожидает ответ в формате JSON с полем "sql".
    Если SQL-запрос не был сгенерирован, выбрасывает исключение.
    Args:
    - question: строка с вопросом пользователя на русском языке.
        Returns:
    - Сгенерированный SQL-запрос в виде строки.
    """
    resp = await _get_client().chat.completions.create(
        model=_model(),
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": SQL_SYSTEM},
            {"role": "user", "content": question},
        ],
    )
    content = resp.choices[0].message.content or "{}"
    data = json.loads(content)
    sql = data.get("sql", "").strip()
    if not sql:
        raise ValueError("Модель не вернула SQL-запрос")
    return sql


async def compose_answer(question: str, rows: list[dict]) -> str:
    """
    Генерирует текстовый ответ с рекомендацией на основе вопроса пользователя и найденных строк из базы.
    Args:
    - question: строка с вопросом пользователя на русском языке.
    - rows: список словарей, представляющих найденные строки из базы данных.
    Returns:
    - Сформулированный текстовый ответ с рекомендацией.
    """
    payload = {
        "вопрос": question,
        "найдено_поставщиков": len(rows),
        "поставщики": rows,
    }
    resp = await _get_client().chat.completions.create(
        model=_model(),
        messages=[
            {"role": "system", "content": ANSWER_SYSTEM},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ],
    )
    return (resp.choices[0].message.content or "").strip()
