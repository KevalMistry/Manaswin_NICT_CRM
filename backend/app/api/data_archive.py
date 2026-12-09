from __future__ import annotations

import csv
import io

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import func, select

from app.api.audit import record_audit
from app.api.dependencies import DatabaseSession, branch_scope, check_branch_access, require_roles
from app.models.branch import Branch
from app.models.data_archive import DataArchiveImport, DataArchiveRecord
from app.models.user import User
from app.schemas.data_archive import (
    ArchiveDataType,
    DataArchiveImportResponse,
    DataArchiveRecordResponse,
    DataArchiveRecordsResponse,
)
from app.services.data_archive import parse_archive_file


router = APIRouter(prefix="/api/data-archive", tags=["Data Archive"])
ArchiveUser = require_roles("Super Admin", "Branch Admin", "Staff", "Counsellor")
MAX_UPLOAD_BYTES = 15 * 1024 * 1024


def _get_import(
    db: DatabaseSession, import_id: int, current_user: User
) -> DataArchiveImport:
    archive_import = db.get(DataArchiveImport, import_id)
    if archive_import is None:
        raise HTTPException(status_code=404, detail="Archive import not found")
    check_branch_access(current_user, archive_import.branch_id)
    return archive_import


def _record_query(import_id: int, search: str | None):
    query = select(DataArchiveRecord).where(DataArchiveRecord.import_id == import_id)
    if search:
        query = query.where(DataArchiveRecord.search_text.ilike(f"%{search}%"))
    return query


def _csv_safe_value(value: object) -> str:
    text = "" if value is None else str(value)
    if text.startswith(("=", "+", "-", "@", "\t", "\r")):
        return f"'{text}"
    return text


@router.post(
    "/imports",
    response_model=DataArchiveImportResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_archive(
    db: DatabaseSession,
    current_user: User = Depends(ArchiveUser),
    data_type: ArchiveDataType = Form(...),
    branch_id: int | None = Form(default=None),
    file: UploadFile = File(...),
) -> DataArchiveImport:
    if current_user.role.name == "Super Admin":
        if branch_id is None:
            raise HTTPException(status_code=400, detail="Select a branch for this import")
        target_branch_id = branch_id
    else:
        check_branch_access(current_user, branch_id)
        target_branch_id = current_user.branch_id
        if target_branch_id is None:
            raise HTTPException(status_code=403, detail="Your account is not assigned to a branch")

    branch = db.get(Branch, target_branch_id)
    if branch is None or not branch.is_active:
        raise HTTPException(status_code=400, detail="Active branch does not exist")

    original_filename = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1][:255]
    if not original_filename:
        raise HTTPException(status_code=400, detail="Choose a file to upload")
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if not content:
        raise HTTPException(status_code=400, detail="The uploaded file is empty")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Files must be 15 MB or smaller")

    try:
        columns, parsed_records = parse_archive_file(original_filename, content)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    finally:
        await file.close()

    archive_import = DataArchiveImport(
        data_type=data_type,
        original_filename=original_filename,
        branch_id=target_branch_id,
        created_by_id=current_user.id,
        columns=columns,
        record_count=len(parsed_records),
    )
    db.add(archive_import)
    db.flush()
    db.add_all(
        DataArchiveRecord(
            import_id=archive_import.id,
            row_number=index,
            data=row,
            search_text=" ".join(str(value) for value in row.values() if value is not None),
        )
        for index, row in enumerate(parsed_records, start=2)
    )
    record_audit(
        db,
        current_user.id,
        "data_archive_imported",
        "data_archive_import",
        archive_import.id,
        {"data_type": data_type, "branch_id": target_branch_id, "record_count": len(parsed_records)},
    )
    db.commit()
    db.refresh(archive_import)
    return archive_import


@router.get("/imports", response_model=list[DataArchiveImportResponse])
def list_archive_imports(
    db: DatabaseSession,
    current_user: User = Depends(ArchiveUser),
    data_type: ArchiveDataType | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
) -> list[DataArchiveImport]:
    query = select(DataArchiveImport).order_by(DataArchiveImport.created_at.desc())
    scope = branch_scope(current_user)
    if scope is not None:
        query = query.where(DataArchiveImport.branch_id == scope)
    if data_type is not None:
        query = query.where(DataArchiveImport.data_type == data_type)
    return list(db.scalars(query.offset(offset).limit(limit)).all())


@router.get(
    "/imports/{import_id}/records", response_model=DataArchiveRecordsResponse
)
def list_archive_records(
    import_id: int,
    db: DatabaseSession,
    current_user: User = Depends(ArchiveUser),
    search: str | None = Query(default=None, min_length=1, max_length=100),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
) -> DataArchiveRecordsResponse:
    archive_import = _get_import(db, import_id, current_user)
    query = _record_query(import_id, search)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    records = list(
        db.scalars(
            query.order_by(DataArchiveRecord.row_number)
            .offset(offset)
            .limit(limit)
        ).all()
    )
    return DataArchiveRecordsResponse(
        columns=archive_import.columns,
        total=total,
        offset=offset,
        limit=limit,
        items=[DataArchiveRecordResponse.model_validate(record) for record in records],
    )


@router.get("/imports/{import_id}/export")
def export_archive_records(
    import_id: int,
    db: DatabaseSession,
    current_user: User = Depends(ArchiveUser),
    search: str | None = Query(default=None, min_length=1, max_length=100),
) -> Response:
    archive_import = _get_import(db, import_id, current_user)
    records = list(
        db.scalars(
            _record_query(import_id, search).order_by(DataArchiveRecord.row_number)
        ).all()
    )
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow([_csv_safe_value(column) for column in archive_import.columns])
    for record in records:
        writer.writerow(
            [_csv_safe_value(record.data.get(column)) for column in archive_import.columns]
        )
    return Response(
        content="\ufeff" + output.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                f'attachment; filename="archive-{archive_import.id}-records.csv"'
            )
        },
    )
