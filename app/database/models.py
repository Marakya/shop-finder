import os
import re
from datetime import datetime

from sqlalchemy import Column, Float, Integer, Text, create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session

class Base(DeclarativeBase):
    pass


class Supplier(Base):
    """
    Модель для таблицы поставщиков.
    """
    __tablename__ = "suppliers"

    id               = Column(Integer, primary_key=True)
    name             = Column(Text, nullable=False)
    category         = Column(Text, nullable=False)
    city             = Column(Text)
    region           = Column(Text)
    phone            = Column(Text)
    email            = Column(Text)
    website          = Column(Text)
    source           = Column(Text)
    moq_kg           = Column(Integer)
    min_order_note   = Column(Text)
    price_note       = Column(Text)
    certificates     = Column(Text)
    delivery_terms   = Column(Text)
    operating_region = Column(Text)
    rating           = Column(Float)
    notes            = Column(Text)


class SearchHistory(Base):
    """
    Модель для хранения истории поисковых запросов.
    """
    __tablename__ = "search_history"

    id           = Column(Integer, primary_key=True)
    query        = Column(Text, nullable=False)
    sql_query    = Column(Text)
    result_count = Column(Integer)
    created_at   = Column(Text, default=lambda: datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"))