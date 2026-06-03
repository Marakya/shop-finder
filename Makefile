.DEFAULT_GOAL := help

.PHONY: help install run api seed db-reset add lock upgrade


install:
	uv sync

run:
	uv run streamlit run streamlit_app.py

api:
	uv run python run.py

seed:
	uv run python -m app.database.insert_db

db-reset:
	uv run python -m app.database.insert_db --force

add:
	uv run python -m app.database.add_suppliers

lock:
	uv lock

upgrade:
	uv lock --upgrade
