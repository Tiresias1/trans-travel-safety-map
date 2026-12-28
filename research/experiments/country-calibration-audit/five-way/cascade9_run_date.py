#!/usr/bin/env python3
"""Explicit execution-date convention for active CASCADE-9 lanes.

Historical lane imports do not call this module.  Every active real
CASCADE9/RERATE9/focal/freeze/sync process must receive the same
CASCADE9_RUN_DATE=YYYYMMDD from its parent; there is deliberately no default.
"""
from __future__ import annotations

import os
import re
from datetime import datetime

_ENV = "CASCADE9_RUN_DATE"
_RE = re.compile(r"^[0-9]{8}$")


class RunDateError(RuntimeError):
    pass


def validate_run_date(value: str) -> str:
    if not isinstance(value, str) or not _RE.fullmatch(value):
        raise RunDateError(f"{_ENV} must be exactly YYYYMMDD, got {value!r}")
    try:
        datetime.strptime(value, "%Y%m%d")
    except ValueError as exc:
        raise RunDateError(f"{_ENV} is not a valid calendar date: {value!r}") from exc
    return value


def require_run_date(environ=None) -> str:
    environ = os.environ if environ is None else environ
    value = environ.get(_ENV)
    if value is None:
        raise RunDateError(f"active CASCADE-9 lane requires explicit {_ENV}=YYYYMMDD")
    return validate_run_date(value)


def iso_run_date(value: str) -> str:
    value = validate_run_date(value)
    return f"{value[:4]}-{value[4:6]}-{value[6:]}"
