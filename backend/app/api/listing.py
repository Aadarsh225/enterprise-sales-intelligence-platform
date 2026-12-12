"""Shared paging and search helpers for list endpoints.

Paging is opt-in so existing clients keep working:

- Without ``limit`` a list endpoint returns every matching record as a plain
  list, exactly as before (filters still apply).
- With ``limit`` it returns one page: ``{"items", "total", "limit", "offset"}``,
  where ``total`` counts every match across all pages.
"""
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from fastapi import HTTPException, Query
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import InstrumentedAttribute, Session

MAX_PAGE_SIZE = 500
MAX_SEARCH_LENGTH = 100


@dataclass
class PageParams:
    limit: int | None
    offset: int


def page_params(
    limit: int | None = Query(
        default=None, ge=1, le=MAX_PAGE_SIZE, description="Page size; when set, the response is a page with a total"
    ),
    offset: int = Query(default=0, ge=0, description="Records to skip; requires limit"),
) -> PageParams:
    if offset and limit is None:
        raise HTTPException(status_code=422, detail="offset requires limit")
    return PageParams(limit=limit, offset=offset)


def search_query(
    search: str | None = Query(default=None, max_length=MAX_SEARCH_LENGTH, description="Case-insensitive text search"),
) -> str | None:
    term = (search or "").strip()
    return term or None


def matches(term: str, columns: Iterable[InstrumentedAttribute]):
    """A condition matching records whose columns contain the term, ignoring case."""
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    pattern = f"%{escaped}%"
    return or_(*(column.ilike(pattern, escape="\\") for column in columns))


def list_or_page(db: Session, statement: Select, page: PageParams, serialize: Callable) -> list | dict:
    """Run a list query, paging it when the client asked for a page."""
    if page.limit is None:
        return [serialize(row) for row in db.scalars(statement)]

    total = db.scalar(select(func.count()).select_from(statement.order_by(None).subquery()))
    rows = db.scalars(statement.limit(page.limit).offset(page.offset))
    return {
        "items": [serialize(row) for row in rows],
        "total": total,
        "limit": page.limit,
        "offset": page.offset,
    }


def page_list(rows: list, page: PageParams) -> list | dict:
    """list_or_page for rows already in memory: the same response contract."""
    if page.limit is None:
        return rows
    return {
        "items": rows[page.offset : page.offset + page.limit],
        "total": len(rows),
        "limit": page.limit,
        "offset": page.offset,
    }
