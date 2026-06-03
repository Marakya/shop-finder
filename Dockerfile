FROM python:3.12-slim

# Устанавливаем uv из официального образа
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

# Сначала только файлы зависимостей — слой кэшируется при изменении кода
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

# Копируем код
COPY app/ ./app/
COPY streamlit_app.py ./

EXPOSE 8501

# Streamlit должен слушать 0.0.0.0 иначе недоступен снаружи контейнера
CMD ["uv", "run", "streamlit", "run", "streamlit_app.py", \
     "--server.port=8501", \
     "--server.address=0.0.0.0", \
     "--server.headless=true"]
