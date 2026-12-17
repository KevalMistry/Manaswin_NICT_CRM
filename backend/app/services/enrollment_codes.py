from __future__ import annotations

import re

from sqlalchemy import select

from app.models.enrollment import Enrollment

ENROLLMENT_CODE_PREFIX = "ENR-"
_ENROLLMENT_CODE_RE = re.compile(r"^ENR-(\d+)$")


def generate_enrollment_code(db) -> str:
    """Generate the next sequential enrollment ID (e.g. ENR-0001)."""
    max_n = 0
    for code in db.scalars(select(Enrollment.enrollment_code)).all():
        match = _ENROLLMENT_CODE_RE.match((code or "").strip())
        if match:
            max_n = max(max_n, int(match.group(1)))
    for number in range(max_n + 1, max_n + 10000):
        candidate = f"{ENROLLMENT_CODE_PREFIX}{number:04d}"
        exists = db.scalar(select(Enrollment.id).where(Enrollment.enrollment_code == candidate))
        if exists is None:
            return candidate
    raise RuntimeError("Could not generate a unique enrollment ID")
