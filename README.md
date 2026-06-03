# Shop Finder — Сервис поиска поставщиков продуктов питания

Веб-приложение на Streamlit для поиска поставщиков продуктов питания. Поддерживает два режима:

1. **Поиск в базе** — запрос на естественном языке превращается в SQL через LLM и выполняется против SQLite Cloud
2. **Поиск в интернете** — DuckDuckGo + загрузка полного текста страниц + LLM-извлечение структурированных данных с сохранением в базу

---

## Архитектура

```
streamlit_app.py          — Streamlit-фронтенд (основной интерфейс)
run.py                    — запуск FastAPI-сервера через uvicorn

app/
├── main.py               — FastAPI-приложение
├── llm.py                — LLM-клиент (OpenRouter): nl_to_sql, compose_answer
├── prompts.py            — системные промпты для всех LLM-вызовов
├── schemas.py            — Pydantic-схемы для API
├── database/
│   ├── models.py         — SQLAlchemy ORM: Supplier, SearchHistory
│   ├── database.py       — движок, init_db, run_select, save_search, save_suppliers
│   ├── seed_data.py      — начальные данные (17 поставщиков)
│   ├── insert_db.py      — CLI-скрипт инициализации БД
│   └── add_suppliers.py  — CLI-скрипт добавления новых записей
└── web_search/
    ├── web_search.py     — DuckDuckGo-поиск + загрузка страниц + LLM-извлечение
    └── routers/
        └── harvest.py    — FastAPI-роутер /api/harvest/*
```

### Пайплайн «Поиск в базе»

```
Вопрос пользователя
    → nl_to_sql()     LLM генерирует SELECT-запрос
    → run_select()    выполняется в SQLite Cloud
    → compose_answer() LLM формулирует рекомендацию
    → вывод в Streamlit
```

### Пайплайн «Найти в интернете»

```
Запрос пользователя
    → search_web()      DuckDuckGo: список ссылок со сниппетами
    → fetch_pages()     параллельная загрузка полного текста страниц (httpx)
    → extract_suppliers() LLM извлекает структурированные данные
    → пользователь выбирает поставщиков → save_suppliers() → SQLite Cloud
```

---

## Требования

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) — менеджер пакетов и виртуальных окружений
- Аккаунт [SQLite Cloud](https://sqlitecloud.io/) — облачная БД
- Аккаунт [OpenRouter](https://openrouter.ai/) — LLM API

---

## Установка и запуск

### 1. Клонировать репозиторий

```bash
git clone <url>
cd shop-finder
```

### 2. Создать `.env`

```bash
cp .env.example .env   # или создать вручную
```

Содержимое `.env`:

```env
# SQLite Cloud — строка подключения
DATABASE_URL=sqlitecloud://xxxxxxxx.g5.sqlite.cloud:8860/mydb.sqlitecloud?apikey=YOUR_KEY

# OpenRouter
OPENROUTER_API_KEY=sk-or-v1-xxxxxxxxxx
OPENROUTER_MODEL=nvidia/nemotron-3-super-120b-a12b:free
```

> Для локальной работы без SQLite Cloud можно использовать:
> `DATABASE_URL=sqlite:///suppliers.db`

### 3. Установить зависимости

```bash
make install
# или: uv sync
```

### 4. Инициализировать базу данных

```bash
make seed
# Создаёт таблицы и загружает 17 начальных поставщиков
```

### 5. Запустить Streamlit

```bash
make run
# или: uv run streamlit run streamlit_app.py
```

Приложение откроется по адресу **http://localhost:8501**

---

## Запуск через Docker

### Сборка образа

```bash
docker build -t shop-finder .
```

### Запуск контейнера

```bash
docker run -p 8501:8501 --env-file .env shop-finder
```

Приложение доступно на **http://localhost:8501**

> `.env` не копируется в образ — передаётся через `--env-file` при запуске.

### Docker Hub


```
Образ можно запустить на любой машине без клонирования репозитория:

```bash
docker run -p 8501:8501 --env-file .env marakya/shop-finder:latest
```

---

## FastAPI (опционально)

REST API доступно параллельно со Streamlit:

```bash
make api
# или: uv run python run.py
# Swagger UI: http://localhost:8000/docs
```

### Эндпоинты

| Метод | Путь | Описание |
|-------|------|----------|
| GET | `/api/health` | Проверка работоспособности |
| POST | `/api/search` | Поиск поставщиков по тексту |
| GET | `/api/history` | История поисков |
| POST | `/api/harvest/search` | Поиск поставщиков в интернете |
| POST | `/api/harvest/save` | Сохранение найденных поставщиков в БД |

---

## Управление базой данных

```bash
# Добавить начальные данные (17 поставщиков из seed_data.py)
make seed

# Полный сброс и переинициализация БД
make db-reset

# Добавить поставщиков из add_suppliers.py
make add
```

---

## Makefile — все команды

| Команда | Описание |
|---------|----------|
| `make install` | Установить зависимости (`uv sync`) |
| `make run` | Запустить Streamlit-приложение |
| `make api` | Запустить FastAPI-сервер |
| `make seed` | Инициализировать БД начальными данными |
| `make db-reset` | Сбросить и переинициализировать БД |
| `make add` | Добавить поставщиков из `add_suppliers.py` |
| `make lock` | Обновить `uv.lock` |
| `make upgrade` | Обновить все зависимости |

---

## Переменные окружения

| Переменная | Обязательная | Описание |
|------------|-------------|----------|
| `DATABASE_URL` | да | Строка подключения к БД (`sqlitecloud://...` или `sqlite:///...`) |
| `OPENROUTER_API_KEY` | да | API-ключ OpenRouter |
| `OPENROUTER_MODEL` | нет | Модель LLM (по умолчанию `nvidia/nemotron-3-super-120b-a12b:free`) |

---

## Структура базы данных

### `suppliers`

| Поле | Тип | Описание |
|------|-----|----------|
| id | INTEGER | Первичный ключ |
| name | TEXT | Название компании |
| category | TEXT | Категория: `ингредиенты`, `упаковка`, `молочная продукция`, `мясо и птица`, `специи`, `готовая продукция`, `напитки`, `оборудование` |
| city | TEXT | Город (с заглавной буквы: `Москва`) |
| region | TEXT | Субъект РФ |
| phone | TEXT | Телефон |
| email | TEXT | Email |
| website | TEXT | Сайт |
| source | TEXT | Источник информации |
| moq_kg | INTEGER | Минимальный заказ в кг (NULL если другие единицы) |
| min_order_note | TEXT | Описание минимального заказа |
| price_note | TEXT | Примерная цена |
| certificates | TEXT | Сертификаты |
| delivery_terms | TEXT | Условия доставки |
| operating_region | TEXT | Регион работы |
| rating | REAL | Рейтинг 0–5 |
| notes | TEXT | Заметки |

### `search_history`

| Поле | Тип | Описание |
|------|-----|----------|
| id | INTEGER | Первичный ключ |
| query | TEXT | Запрос пользователя |
| sql_query | TEXT | Сгенерированный SQL |
| result_count | INTEGER | Количество найденных результатов |
| created_at | TEXT | Дата и время (UTC) |

---

## Технологии

| Слой | Технология |
|------|-----------|
| Фронтенд | [Streamlit](https://streamlit.io/) |
| API | [FastAPI](https://fastapi.tiangolo.com/) + [uvicorn](https://www.uvicorn.org/) |
| ORM | [SQLAlchemy](https://www.sqlalchemy.org/) 2.0 |
| База данных | [SQLite Cloud](https://sqlitecloud.io/) / SQLite |
| LLM | [OpenRouter](https://openrouter.ai/) (OpenAI-совместимый API) |
| Веб-поиск | [DDGS](https://pypi.org/project/ddgs/) (DuckDuckGo) + [httpx](https://www.python-httpx.org/) |
| Пакеты | [uv](https://docs.astral.sh/uv/) |
| Контейнер | Docker |
