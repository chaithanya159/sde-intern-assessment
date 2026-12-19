"""Safe ways to mention caller-supplied text inside an error message.

Error messages are read by a model. Anything a caller typed that is copied into one is a channel for
prompt injection (and a way to bounce a huge string back). So we only ever quote values that look like
an id or an identifier; everything else is described, never repeated.
"""
from __future__ import annotations

import re
from typing import Any

_ID = re.compile(r"[A-Za-z]{1,3}\d{1,6}")           # ST001, P014, S005
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,29}")  # student_id, list_students


def safe_id(value: Any) -> str:
    return value if isinstance(value, str) and _ID.fullmatch(value) else "<invalid id>"


def safe_name(value: Any) -> str:
    return f"'{value}'" if isinstance(value, str) and _NAME.fullmatch(value) else "<unrecognised name>"


def is_storable(text: str) -> bool:
    """False for text that cannot be written to a UTF-8 file (e.g. a lone surrogate)."""
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True
