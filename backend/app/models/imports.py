"""CSV import runs (data engineering, Day 19).

One row per uploaded file, whether it was only validated (a dry run) or
imported. The rows themselves land in their business tables; this table keeps
the outcome and the rejected rows' errors for the import history.
"""
import uuid

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, String, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.mixins import CreatedAtMixin, UUIDPrimaryKeyMixin

IMPORT_RESOURCES = ("customers", "products")
# VALIDATED: a dry run (nothing written). IMPORTED: rows were written.
# REJECTED: a real run that wrote nothing because rows had errors.
IMPORT_STATUSES = ("VALIDATED", "IMPORTED", "REJECTED")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class ImportBatch(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "import_batches"
    __table_args__ = (
        CheckConstraint(_in("resource_type", IMPORT_RESOURCES), name="resource_type"),
        CheckConstraint(_in("status", IMPORT_STATUSES), name="status"),
        CheckConstraint(
            "total_rows >= 0 AND valid_rows >= 0 AND imported_rows >= 0 AND rejected_rows >= 0",
            name="row_counts_non_negative",
        ),
    )

    resource_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    dry_run: Mapped[bool] = mapped_column(Boolean, nullable=False)
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False)
    valid_rows: Mapped[int] = mapped_column(Integer, nullable=False)
    imported_rows: Mapped[int] = mapped_column(Integer, nullable=False)
    rejected_rows: Mapped[int] = mapped_column(Integer, nullable=False)
    # [{"row": 3, "field": "email", "message": "..."}], capped (see services/ingest.py).
    errors: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
