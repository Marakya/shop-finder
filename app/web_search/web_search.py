import asyncio
import json
import os
import re

import httpx
from ddgs import DDGS
from openai import AsyncOpenAI

from ..prompts import HARVEST_SYSTEM

_client: AsyncOpenAI | None = None

_STRIP_SCRIPTS = re.compile(
    r'<(?:script|style|noscript)[^>]*>.*?</(?:script|style|noscript)>',
    re.DOTALL | re.IGNORECASE,
)
_STRIP_TAGS = re.compile(r'<[^>]+>')
_WHITESPACE = re.compile(r'\s+')

_HEADERS = {
    'User-Agent': (
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
        'AppleWebKit/537.36 (KHTML, like Gecko) '
        'Chrome/124.0.0.0 Safari/537.36'
    ),
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'ru-RU,ru;q=0.9,en;q=0.8',
}


def _get_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = AsyncOpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=os.getenv("OPENROUTER_API_KEY", ""),
        )
    return _client


def _decode_response(r: httpx.Response) -> str:
    """Декодирует тело ответа с автоопределением кодировки (в т.ч. windows-1251)."""
    raw = r.content
    # Пробуем charset из Content-Type
    ct = r.headers.get('content-type', '')
    charset_match = re.search(r'charset=([^\s;]+)', ct, re.IGNORECASE)
    if charset_match:
        enc = charset_match.group(1).strip('"\'')
        try:
            return raw.decode(enc, errors='replace')
        except (LookupError, UnicodeDecodeError):
            pass
    # Пробуем найти charset в <meta> теге
    head_sample = raw[:4096].decode('ascii', errors='replace')
    meta_match = re.search(r'charset=["\']?([^"\';\s>]+)', head_sample, re.IGNORECASE)
    if meta_match:
        enc = meta_match.group(1)
        try:
            return raw.decode(enc, errors='replace')
        except (LookupError, UnicodeDecodeError):
            pass
    # Fallback: utf-8
    return raw.decode('utf-8', errors='replace')


def _strip_html(html: str) -> str:
    text = _STRIP_SCRIPTS.sub(' ', html)
    text = _STRIP_TAGS.sub(' ', text)
    return _WHITESPACE.sub(' ', text).strip()


async def _fetch_one(client: httpx.AsyncClient, url: str) -> str:
    """Загружает одну страницу, возвращает чистый текст до 3000 символов."""
    if not url:
        return ''
    try:
        r = await client.get(url, timeout=7.0, follow_redirects=True)
        if 'text/html' not in r.headers.get('content-type', '').lower():
            return ''
        text = _decode_response(r)
        return _strip_html(text)[:3000]
    except Exception:
        return ''


async def fetch_pages(results: list[dict]) -> list[dict]:
    """Параллельно загружает полный текст страниц и добавляет в результаты как 'page_text'."""
    urls = [r.get('href', '') for r in results]
    async with httpx.AsyncClient(headers=_HEADERS) as client:
        texts = await asyncio.gather(*[_fetch_one(client, url) for url in urls])
    return [{**r, 'page_text': t} for r, t in zip(results, texts)]


def search_web(query: str, max_results: int = 8) -> list[dict]:
    """Возвращает список результатов DDG (без полного текста страниц)."""
    return list(DDGS().text(
        f"{query} поставщик оптом",
        max_results=max_results,
        region="ru-ru",
    ))


async def extract_suppliers(query: str, results: list[dict]) -> list[dict]:
    """Извлекает структурированные данные поставщиков из результатов поиска.

    results должны содержать 'page_text' (от fetch_pages) для полного контекста.
    """
    blocks = []
    for i, r in enumerate(results):
        page_text = r.get('page_text', '')
        parts = [
            f"[{i+1}] {r.get('title', '')}",
            f"URL: {r.get('href', '')}",
            f"Сниппет: {r.get('body', '')}",
        ]
        if page_text:
            parts.append(f"Текст страницы: {page_text}")
        blocks.append('\n'.join(parts))

    resp = await _get_client().chat.completions.create(
        model=os.getenv("OPENROUTER_MODEL", "nvidia/nemotron-3-super-120b-a12b:free"),
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": HARVEST_SYSTEM},
            {
                "role": "user",
                "content": f"Запрос: {query}\n\nРезультаты поиска:\n\n" + "\n\n---\n\n".join(blocks),
            },
        ],
    )
    content = resp.choices[0].message.content or "{}"
    data = json.loads(content)
    return data.get("suppliers", [])
