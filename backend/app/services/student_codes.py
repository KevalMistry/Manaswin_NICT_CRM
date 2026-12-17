from __future__ import annotations

import re

from sqlalchemy import select

from app.models.student import Student

STUDENT_CODE_PREFIX = "STU-"
_STUDENT_CODE_RE = re.compile(r"^STU-(\d+)$")


def _next_student_sequence(db) -> int:
    """Return the next numeric sequence for student codes.

    Considers existing STU-<number> codes so the series continues even after
    manual imports or legacy non-sequential IDs.
    """
    max_n = 0
    for code in db.scalars(select(Student.student_code)).all():
        match = _STUDENT_CODE_RE.match((code or "").strip())
        if match:
            max_n = max(max_n, int(match.group(1)))
    return max_n + 1


def generate_student_code(db) -> str:
    """Generate the next sequential student ID (e.g. STU-0001)."""
    start = _next_student_sequence(db)
    for number in range(start, start + 10000):
        candidate = f"{STUDENT_CODE_PREFIX}{number:04d}"
        exists = db.scalar(select(Student.id).where(Student.student_code == candidate))
        if exists is None:
            return candidate
    raise RuntimeError("Could not generate a unique student ID")
