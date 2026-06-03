from pydantic import BaseModel


class SearchRequest(BaseModel):
    query: str


class SearchResponse(BaseModel):
    query: str
    sql: str | None = None
    rows: list[dict] = []
    answer: str
    error: str | None = None
