"""CSV and Excel imports: validate or load customers and products, and review past runs.

ADMIN and MANAGER can run imports and see the history. The file travels
inside a JSON body (the frontend gateway only forwards JSON): a CSV as its
text, an .xlsx workbook base64-encoded. The size limit applies to that text.
"""
import base64
import binascii
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.listing import PageParams, list_or_page, page_params
from app.core.permissions import require_role
from app.core.security import parse_user_id
from app.db.errors import is_unique_violation
from app.db.session import get_db
from app.models.identity import User
from app.models.imports import IMPORT_RESOURCES, ImportBatch
from app.schemas.common import APIResponse
from app.services import ingest

router = APIRouter(prefix="/imports", tags=["Data imports"])

ROLES = ("ADMIN", "MANAGER")
MAX_CONTENT_CHARS = 2_000_000
Resource = Literal[IMPORT_RESOURCES]


class ImportRequest(BaseModel):
    file_name: str = Field(min_length=1, max_length=255)
    content: str = Field(
        min_length=1,
        max_length=MAX_CONTENT_CHARS,
        description="The CSV file's text (UTF-8), or the .xlsx workbook base64-encoded",
    )
    file_type: Literal["csv", "xlsx"] = Field(default="csv", description="csv, or xlsx for an Excel workbook (first worksheet)")
    dry_run: bool = Field(default=True, description="Validate only; write nothing")
    skip_invalid: bool = Field(default=False, description="Import the valid rows even if other rows have errors")


def serialize_batch(batch: ImportBatch, user: User | None = None) -> dict:
    return {
        "id": str(batch.id),
        "resource_type": batch.resource_type,
        "file_name": batch.file_name,
        "status": batch.status,
        "dry_run": batch.dry_run,
        "total_rows": batch.total_rows,
        "valid_rows": batch.valid_rows,
        "imported_rows": batch.imported_rows,
        "rejected_rows": batch.rejected_rows,
        "errors": batch.errors,
        "created_by": str(batch.created_by) if batch.created_by else None,
        "created_by_email": user.email if user else None,
        "created_at": batch.created_at.isoformat() if batch.created_at else None,
    }


@router.get("/templates/{resource}", response_model=APIResponse)
def get_template(resource: Resource, current_user: dict = Depends(require_role(*ROLES))):
    spec = ingest.SPECS[resource]
    return APIResponse(
        message="Template retrieved successfully",
        data={
            "resource_type": resource,
            "required": list(spec.required),
            "optional": list(spec.optional),
            "header": ingest.template(resource).strip(),
            "max_rows": ingest.MAX_ROWS,
        },
    )


@router.post("/{resource}", response_model=APIResponse, status_code=201)
def create_import(
    resource: Resource,
    request: ImportRequest,
    current_user: dict = Depends(require_role(*ROLES)),
    db: Session = Depends(get_db),
):
    user_id = parse_user_id(current_user["sub"])
    content: str | bytes = request.content
    if request.file_type == "xlsx":
        try:
            content = base64.b64decode(request.content, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(status_code=422, detail="An .xlsx file must be sent base64-encoded")
    try:
        batch = ingest.run_import(
            db,
            resource,
            request.file_name,
            content,
            dry_run=request.dry_run,
            skip_invalid=request.skip_invalid,
            user_id=user_id,
            file_type=request.file_type,
        )
    except ingest.FileError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if is_unique_violation(exc):
            # Another request created one of these codes after validation.
            raise HTTPException(status_code=409, detail="A record in the file was created by someone else meanwhile; run the import again")
        raise
    db.refresh(batch)

    messages = {
        "VALIDATED": "File validated; nothing was imported",
        "IMPORTED": f"Imported {batch.imported_rows} row(s)",
        "REJECTED": "Nothing was imported: fix the rows with errors or skip them",
    }
    return APIResponse(message=messages[batch.status], data=serialize_batch(batch, db.get(User, user_id)))


@router.get("", response_model=APIResponse)
def list_imports(
    resource_type: Resource | None = Query(default=None),
    page: PageParams = Depends(page_params),
    current_user: dict = Depends(require_role(*ROLES)),
    db: Session = Depends(get_db),
):
    statement = select(ImportBatch).order_by(ImportBatch.created_at.desc(), ImportBatch.id.desc())
    if resource_type is not None:
        statement = statement.where(ImportBatch.resource_type == resource_type)
    users = {u.id: u for u in db.scalars(select(User))}

    def serialize(batch: ImportBatch) -> dict:
        data = serialize_batch(batch, users.get(batch.created_by))
        # The list shows counts only; errors are on GET /imports/{id}.
        data["error_count"] = len(data.pop("errors"))
        return data

    return APIResponse(message="Imports retrieved successfully", data=list_or_page(db, statement, page, serialize))


@router.get("/{import_id}", response_model=APIResponse)
def get_import(
    import_id: uuid.UUID,
    current_user: dict = Depends(require_role(*ROLES)),
    db: Session = Depends(get_db),
):
    batch = db.get(ImportBatch, import_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="Import not found")
    user = db.get(User, batch.created_by) if batch.created_by else None
    return APIResponse(message="Import retrieved successfully", data=serialize_batch(batch, user))
