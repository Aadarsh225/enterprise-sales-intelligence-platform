"""Reusable column definitions shared by the models."""
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Uuid, func, text
from sqlalchemy.orm import Mapped, mapped_column


class UUIDPrimaryKeyMixin:
    # Generated in Python so the ID is known before flushing, and also by the
    # database (gen_random_uuid) for rows inserted with plain SQL.
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        sort_order=-100,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )


class CreatedAtMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), sort_order=100
    )


class TimestampMixin(CreatedAtMixin):
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
        sort_order=101,
    )


class IsActiveMixin:
    is_active: Mapped[bool] = mapped_column(
        nullable=False, default=True, server_default=text("true"), sort_order=99
    )
