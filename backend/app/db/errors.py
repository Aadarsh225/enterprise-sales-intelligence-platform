"""Helpers for interpreting database errors and committing safely."""
from decimal import ROUND_HALF_UP, Decimal

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

# PostgreSQL SQLSTATE codes
UNIQUE_VIOLATION = "23505"
FOREIGN_KEY_VIOLATION = "23503"
# Raised instead of 23503 when deleting a row referenced by an
# ON DELETE RESTRICT foreign key.
RESTRICT_VIOLATION = "23001"

CENT = Decimal("0.01")


def sqlstate(exc: IntegrityError) -> str | None:
    return getattr(exc.orig, "sqlstate", None)


def is_unique_violation(exc: IntegrityError) -> bool:
    return sqlstate(exc) == UNIQUE_VIOLATION


def is_foreign_key_violation(exc: IntegrityError) -> bool:
    return sqlstate(exc) in (FOREIGN_KEY_VIOLATION, RESTRICT_VIOLATION)


def commit_or_409(db: Session, *, unique_detail: str, foreign_key_detail: str | None = None) -> None:
    """Commit the session; on an integrity error roll back and raise HTTP 409.

    Covers races that pass the application's own checks, for example two
    simultaneous requests creating the same code.
    """
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if is_foreign_key_violation(exc) and foreign_key_detail:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=foreign_key_detail)
        if is_unique_violation(exc):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=unique_detail)
        raise


def to_money(value: Decimal) -> Decimal:
    """Round to cents, half up (the usual commercial rounding)."""
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def money_out(value: Decimal | None) -> float | None:
    """Monetary value as a JSON number, as the API has always returned."""
    return None if value is None else float(value)
