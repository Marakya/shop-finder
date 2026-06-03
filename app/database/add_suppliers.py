from dotenv import load_dotenv

load_dotenv()

from app.database.database import Supplier, engine
from sqlalchemy.orm import Session

NEW_SUPPLIERS = [
    {
        "name": "ЗерноМаркет",
        "category": "ингредиенты",
        "city": "Москва",
        "region": "Московская область",
        "phone": "+7 473 100-20-30",
        "email": "opt@zernomarket.ru",
        "website": "https://zernomarket.ru",
        "source": "Каталог поставщиков",
        "moq_kg": 100,
        "min_order_note": "от 100 кг",
        "price_note": "мука ~14 руб/кг",
        "certificates": "декларации ТР ТС",
        "delivery_terms": "ЦФО 2-3 дня, по РФ ТК",
        "operating_region": "ЦФО, по РФ",
        "rating": 4.3,
        "notes": "Злаковые",
    },
]

with Session(engine) as session:
    before = session.query(Supplier).count()

    session.add_all([Supplier(**s) for s in NEW_SUPPLIERS])
    session.commit()

    after = session.query(Supplier).count()
    print(f"Добавлено: {after - before} поставщик(ов). Всего в базе: {after}.")
