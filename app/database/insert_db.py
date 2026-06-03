import sys

from dotenv import load_dotenv

from app.database.database import Supplier, engine, init_db
from sqlalchemy.orm import Session

load_dotenv()

force = "--force" in sys.argv

print("Инициализация базы данных...")
init_db(force=force)

with Session(engine) as session:
    count = session.query(Supplier).count()
    print(f"Готово. В таблице suppliers: {count} записей.")

    sample = session.query(Supplier).limit(3).all()
    print("\nПервые три поставщика:")
    for s in sample:
        print(f"  [{s.id}] {s.name} — {s.category}, {s.city}, рейтинг {s.rating}")
