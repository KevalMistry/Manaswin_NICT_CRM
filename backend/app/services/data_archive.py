from __future__ import annotations

import csv
import io
import math
from datetime import date, datetime, time
from itertools import islice
from pathlib import Path
from zipfile import BadZipFile

import xlrd
from charset_normalizer import from_bytes
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from xlrd.biffh import XLRDError
from xlrd.xldate import xldate_as_datetime


MAX_ARCHIVE_RECORDS = 50_000
MAX_ARCHIVE_COLUMNS = 250


def _cell_value(value: object) -> object:
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    return value


def _unique_headers(
    values: list[object], existing: list[str] | None = None
) -> list[str]:
    headers: list[str] = []
    seen = {header.casefold() for header in existing or []}
    for index, value in enumerate(values, start=1):
        label = str(value).strip() if value is not None else ""
        if not label:
            label = f"Column {index}"
        base = label
        suffix = 2
        while label.casefold() in seen:
            label = f"{base} ({suffix})"
            suffix += 1
        headers.append(label)
        seen.add(label.casefold())
    return headers


def _normalise_rows(
    rows: list[list[object]],
) -> tuple[list[str], list[dict[str, object]]]:
    if not rows or not any(value is not None and str(value).strip() for value in rows[0]):
        raise ValueError("The file must contain a header row.")
    headers = _unique_headers(rows[0])
    if len(headers) > MAX_ARCHIVE_COLUMNS:
        raise ValueError(f"Files may contain at most {MAX_ARCHIVE_COLUMNS} columns.")

    records: list[dict[str, object]] = []
    for row in rows[1:]:
        values = [_cell_value(value) for value in row]
        if not any(value is not None and str(value).strip() for value in values):
            continue
        if len(values) > MAX_ARCHIVE_COLUMNS:
            raise ValueError(f"Files may contain at most {MAX_ARCHIVE_COLUMNS} columns.")
        while len(values) > len(headers):
            headers.extend(
                _unique_headers([f"Column {len(headers) + 1}"], headers)
            )
        values.extend([None] * (len(headers) - len(values)))
        records.append(dict(zip(headers, values, strict=True)))
        if len(records) > MAX_ARCHIVE_RECORDS:
            raise ValueError(f"Files may contain at most {MAX_ARCHIVE_RECORDS} records.")

    if not records:
        raise ValueError("The file does not contain any data rows.")
    return headers, records


def _parse_csv(content: bytes) -> list[list[object]]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        match = from_bytes(content).best()
        if match is None:
            raise ValueError("The CSV encoding could not be detected.") from None
        text = str(match)

    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    try:
        rows = []
        for row in islice(
            csv.reader(io.StringIO(text, newline=""), dialect),
            MAX_ARCHIVE_RECORDS + 2,
        ):
            if len(row) > MAX_ARCHIVE_COLUMNS:
                raise ValueError(
                    f"Files may contain at most {MAX_ARCHIVE_COLUMNS} columns."
                )
            rows.append(list(row))
        if len(rows) > MAX_ARCHIVE_RECORDS + 1:
            raise ValueError(
                f"Files may contain at most {MAX_ARCHIVE_RECORDS} records."
            )
        return rows
    except csv.Error as error:
        raise ValueError("The CSV file could not be parsed.") from error


def _parse_xlsx(content: bytes) -> list[list[object]]:
    workbook = None
    try:
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        worksheet = workbook.active
        if worksheet.max_column and worksheet.max_column > MAX_ARCHIVE_COLUMNS:
            raise ValueError(
                f"Files may contain at most {MAX_ARCHIVE_COLUMNS} columns."
            )
        rows = [
            list(row)
            for row in islice(
                worksheet.iter_rows(values_only=True), MAX_ARCHIVE_RECORDS + 2
            )
        ]
        if len(rows) > MAX_ARCHIVE_RECORDS + 1:
            raise ValueError(
                f"Files may contain at most {MAX_ARCHIVE_RECORDS} records."
            )
        return rows
    except ValueError:
        raise
    except (BadZipFile, InvalidFileException, OSError) as error:
        raise ValueError("The Excel file is invalid or could not be read.") from error
    finally:
        if workbook is not None:
            workbook.close()


def _parse_xls(content: bytes) -> list[list[object]]:
    workbook = None
    try:
        workbook = xlrd.open_workbook(file_contents=content, on_demand=True)
        sheet = workbook.sheet_by_index(0)
        if sheet.nrows > MAX_ARCHIVE_RECORDS + 1:
            raise ValueError(f"Files may contain at most {MAX_ARCHIVE_RECORDS} records.")
        if sheet.ncols > MAX_ARCHIVE_COLUMNS:
            raise ValueError(f"Files may contain at most {MAX_ARCHIVE_COLUMNS} columns.")
        rows: list[list[object]] = []
        for row_index in range(sheet.nrows):
            values = []
            for column in range(sheet.ncols):
                cell = sheet.cell(row_index, column)
                value = (
                    xldate_as_datetime(cell.value, workbook.datemode)
                    if cell.ctype == xlrd.XL_CELL_DATE
                    else cell.value
                )
                values.append(_cell_value(value))
            rows.append(values)
        return rows
    except ValueError:
        raise
    except (XLRDError, OSError) as error:
        raise ValueError("The Excel file is invalid or could not be read.") from error
    finally:
        if workbook is not None:
            workbook.release_resources()


def parse_archive_file(
    filename: str, content: bytes
) -> tuple[list[str], list[dict[str, object]]]:
    extension = Path(filename).suffix.lower()
    if extension == ".csv":
        rows = _parse_csv(content)
    elif extension == ".xlsx":
        rows = _parse_xlsx(content)
    elif extension == ".xls":
        rows = _parse_xls(content)
    else:
        raise ValueError("Upload a CSV, XLS, or XLSX file.")
    return _normalise_rows(rows)
