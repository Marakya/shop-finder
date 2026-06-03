import asyncio

import nest_asyncio
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

nest_asyncio.apply()
load_dotenv()

from app.database.database import (
    UnsafeQueryError,
    get_recent_searches,
    init_db,
    run_select,
    save_search,
    save_suppliers,
)
from app.llm import compose_answer, nl_to_sql
from app.web_search.web_search import extract_suppliers, fetch_pages, search_web


def _run(coro):
    return asyncio.get_event_loop().run_until_complete(coro)


st.set_page_config(page_title="Поиск поставщиков", page_icon="🥫", layout="wide")


@st.cache_resource
def _bootstrap() -> bool:
    init_db()
    return True


_bootstrap()

EXAMPLES = [
    "упаковка для кофе в Москве с небольшим минимальным заказом",
    "поставщики мяса и птицы на Урале",
    "молочная продукция для кондитерки, юг России",
    "у кого самый высокий рейтинг по специям",
]

COMPARE_COLS = {
    "name": "Поставщик",
    "category": "Категория",
    "city": "Город",
    "min_order_note": "Мин. заказ",
    "price_note": "Цена",
    "rating": "Рейтинг",
    "operating_region": "Регион работы",
}

# состояние 
if "query" not in st.session_state:
    st.session_state.query = ""
if "run" not in st.session_state:
    st.session_state.run = False
if "harvest_candidates" not in st.session_state:
    st.session_state.harvest_candidates = []


def _use_example(q: str) -> None:
    st.session_state.query = q
    st.session_state.run = True


#  боковая панель 
with st.sidebar:
    st.header("История поисков")
    if st.button("Обновить", use_container_width=True):
        st.cache_data.clear()

    @st.cache_data(ttl=30)
    def _load_history():
        return get_recent_searches(15)

    history = _load_history()
    if history:
        for h in history:
            ts = h.get("created_at", "")[:16]
            cnt = h.get("result_count", 0)
            st.markdown(f"**{h['query']}**  \n`{ts}` · {cnt} рез.")
            st.divider()
    else:
        st.caption("Ещё нет поисков.")


# --- вкладки -----------------------------------------------------------------
st.title("Поиск поставщиков продуктов питания")

tab1, tab2 = st.tabs(["🔍 Поиск в базе", "🌐 Найти в интернете"])


# Вкладка 1: поиск в базе (существующий функционал)
with tab1:
    st.caption(
        "Опишите запрос обычными словами. Сервис найдёт поставщиков в SQLite Cloud, "
        "модель сравнит их и подскажет, к кому обратиться в первую очередь."
    )

    st.write("Примеры:")
    cols = st.columns(2)
    for i, ex in enumerate(EXAMPLES):
        cols[i % 2].button(
            ex, key=f"ex{i}", on_click=_use_example, args=(ex,),
            use_container_width=True,
        )

    st.text_input(
        "Ваш запрос",
        key="query",
        placeholder="Категория, город, условия доставки, объём заказа…",
    )
    go = st.button("Найти", type="primary")

    def search(question: str) -> None:
        question = question.strip()
        if not question:
            st.warning("Введите запрос.")
            return

        with st.spinner("Формирую запрос к базе…"):
            try:
                sql = _run(nl_to_sql(question))
            except Exception as e:
                st.error(f"Не удалось разобрать запрос: {e}")
                return

        with st.spinner("Ищу поставщиков в базе…"):
            try:
                rows = run_select(sql)
            except UnsafeQueryError as e:
                st.error(f"Запрос не прошёл проверку безопасности: {e}")
                with st.expander("SQL"):
                    st.code(sql, language="sql")
                return
            except Exception as e:
                st.error(f"Ошибка обращения к базе: {e}")
                return

        save_search(question, sql, len(rows))
        st.cache_data.clear()

        if not rows:
            st.info("По запросу ничего не нашлось. Попробуйте другую категорию или город.")
            with st.expander("SQL"):
                st.code(sql, language="sql")
            return

        with st.spinner("Сравниваю поставщиков…"):
            try:
                answer = _run(compose_answer(question, rows))
            except Exception as e:
                answer = None
                st.warning(f"Поставщики найдены, но рекомендация не сформирована: {e}")

        if answer:
            st.subheader("Рекомендация")
            st.markdown(answer)

        with st.expander("Сгенерированный SQL"):
            st.code(sql, language="sql")

        st.subheader(f"Найдено поставщиков: {len(rows)}")
        df = pd.DataFrame(rows)
        table = df[[c for c in COMPARE_COLS if c in df.columns]].rename(columns=COMPARE_COLS)
        st.dataframe(table, use_container_width=True, hide_index=True)

        st.write("Подробно по каждому:")
        for s in rows:
            with st.expander(f"{s['name']} · {s.get('city', '')} · {s.get('rating', '—')}"):
                details = [
                    ("Категория", "category"), ("Город", "city"), ("Регион", "region"),
                    ("Мин. заказ", "min_order_note"), ("Цена", "price_note"),
                    ("Доставка", "delivery_terms"), ("Регион работы", "operating_region"),
                    ("Сертификаты", "certificates"), ("Рейтинг", "rating"),
                    ("Телефон", "phone"), ("Email", "email"), ("Сайт", "website"),
                    ("Источник", "source"), ("Заметки", "notes"),
                ]
                for label, key in details:
                    val = s.get(key)
                    if val not in (None, ""):
                        if key == "website":
                            st.markdown(f"**{label}:** [{val}]({val})")
                        elif key == "email":
                            st.markdown(f"**{label}:** [{val}](mailto:{val})")
                        else:
                            st.markdown(f"**{label}:** {val}")

    if go or st.session_state.run:
        st.session_state.run = False
        search(st.session_state.query)


# Вкладка 2: поиск в интернете
with tab2:
    st.caption(
        "Поиск через DuckDuckGo + извлечение структурированных данных с помощью LLM. "
        "Найденных поставщиков можно добавить в базу."
    )

    h_col1, h_col2 = st.columns([5, 1])
    h_query = h_col1.text_input(
        "Запрос для поиска в интернете",
        key="harvest_q",
        placeholder="напр. поставщики муки оптом в Москве",
    )
    h_max = h_col2.number_input(
        "Результатов", min_value=3, max_value=15, value=8, step=1, key="harvest_max"
    )

    h_go = st.button("Искать в интернете", type="primary", key="harvest_go")

    if h_go:
        if not h_query:
            st.warning("Введите запрос.")
        else:
            # Шаг 1: поиск DDG
            with st.spinner("Ищу ссылки в DuckDuckGo…"):
                try:
                    raw = search_web(h_query, int(h_max))
                except Exception as e:
                    st.error(f"Ошибка поиска: {e}")
                    raw = []

            if not raw:
                st.warning("Поиск не вернул результатов. Попробуйте другой запрос.")
                st.session_state.harvest_candidates = []
            else:
                # Шаг 2: загрузка полного текста страниц
                with st.spinner(f"Читаю {len(raw)} страниц…"):
                    try:
                        enriched = _run(fetch_pages(raw))
                    except Exception as e:
                        st.error(f"Ошибка загрузки страниц: {e}")
                        enriched = raw  # fallback: только сниппеты

                loaded = sum(1 for r in enriched if r.get('page_text'))
                st.caption(f"Страниц загружено: {loaded} из {len(enriched)}")

                # Шаг 3: LLM-извлечение
                with st.spinner("Извлекаю данные поставщиков…"):
                    try:
                        candidates = _run(extract_suppliers(h_query, enriched))
                    except Exception as e:
                        st.error(f"Ошибка извлечения данных: {e}")
                        candidates = []
                st.session_state.harvest_candidates = candidates

    candidates = st.session_state.harvest_candidates

    if candidates:
        st.success(f"Найдено кандидатов: **{len(candidates)}**. Отметьте тех, кого добавить в базу.")

        for i, s in enumerate(candidates):
            name = s.get("name") or f"Поставщик {i+1}"
            city = s.get("city") or ""
            cat = s.get("category") or ""
            label = f"**{name}**"
            if cat:
                label += f" — {cat}"
            if city:
                label += f", {city}"
            st.checkbox(label, value=True, key=f"hc_{i}")
            with st.expander("Подробнее"):
                detail_fields = [
                    ("Категория", "category"), ("Город", "city"), ("Регион", "region"),
                    ("Мин. заказ", "min_order_note"), ("Цена", "price_note"),
                    ("Доставка", "delivery_terms"), ("Регион работы", "operating_region"),
                    ("Сертификаты", "certificates"), ("Рейтинг", "rating"),
                    ("Телефон", "phone"), ("Email", "email"), ("Сайт", "website"),
                    ("Источник", "source"), ("Заметки", "notes"),
                ]
                for label_d, key in detail_fields:
                    val = s.get(key)
                    if val not in (None, ""):
                        if key in ("website", "source"):
                            st.markdown(f"**{label_d}:** [{val}]({val})")
                        elif key == "email":
                            st.markdown(f"**{label_d}:** [{val}](mailto:{val})")
                        else:
                            st.markdown(f"**{label_d}:** {val}")

        st.divider()
        if st.button("Добавить выбранных в базу", type="primary", key="harvest_save"):
            to_save = [
                s for i, s in enumerate(candidates)
                if st.session_state.get(f"hc_{i}", True)
            ]
            if not to_save:
                st.warning("Не выбрано ни одного поставщика.")
            else:
                with st.spinner("Сохраняю…"):
                    saved, skipped = save_suppliers(to_save)
                if saved:
                    st.success(
                        f"Добавлено: **{saved}** поставщик(ов). "
                        f"Пропущено дубликатов: {skipped}."
                    )
                    st.session_state.harvest_candidates = []
                    st.cache_data.clear()
                else:
                    st.info(f"Все {skipped} поставщиков уже есть в базе.")

    elif not h_go:
        st.caption("Введите запрос и нажмите «Искать в интернете».")
