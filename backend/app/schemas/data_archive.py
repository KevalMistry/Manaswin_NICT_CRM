from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


ArchiveDataType = Literal["students", "enquiries"]


class DataArchiveImportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    data_type: ArchiveDataType
    original_filename: str
    branch_id: int
    columns: list[str]
    record_count: int
    created_at: datetime


class DataArchiveRecordResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    import_id: int
    row_number: int
    data: dict[str, object]


class DataArchiveRecordsResponse(BaseModel):
    columns: list[str]
    total: int
    offset: int
    limit: int
    items: list[DataArchiveRecordResponse]
