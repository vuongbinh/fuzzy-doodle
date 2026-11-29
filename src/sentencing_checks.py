"""Value checks shared by the readers of sentencing records."""

import math


def is_text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def is_finite_number(value: object) -> bool:
    """Reject booleans and numeric strings. Each caller applies its own lower bound."""
    return type(value) in (int, float) and math.isfinite(value)


def label_status(flags) -> str:
    """Call labels reviewed only when every row was reviewed."""
    return "reviewed" if all(flag is True for flag in flags) else "unreviewed"


def is_count(value: object) -> bool:
    return type(value) is int and value >= 0
