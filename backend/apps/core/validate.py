"""Small input validators shared by the services. Each raises a DRF ValidationError that names the field,
so bad input becomes a 400 with a readable message instead of a server error."""
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from rest_framework.exceptions import ValidationError


def fail(field, message):
    raise ValidationError({field: message})


def text(v, field, max_length, required=False):
    if v is None:
        v = ""
    if not isinstance(v, str):
        fail(field, "Enter text.")
    v = v.strip()
    if required and not v:
        fail(field, "This field is required.")
    if len(v) > max_length:
        fail(field, f"Keep this to {max_length} characters or fewer.")
    return v


def integer(v, field, lo=None, hi=None, blank_ok=True):
    if v in (None, ""):
        if blank_ok:
            return None
        fail(field, "This field is required.")
    if isinstance(v, bool):
        fail(field, "Enter a whole number.")
    try:
        if isinstance(v, float) and not v.is_integer():
            raise ValueError
        n = int(v) if not isinstance(v, str) else int(v.strip())
    except (TypeError, ValueError, OverflowError):
        fail(field, "Enter a whole number.")
    if lo is not None and n < lo:
        fail(field, f"Must be {lo} or more.")
    if hi is not None and n > hi:
        fail(field, f"Must be {hi} or less.")
    return n


def decimal(v, field, lo=Decimal(0), hi=Decimal("9999999999999.99")):
    if v in (None, ""):
        return None
    if isinstance(v, bool):
        fail(field, "Enter a number.")
    try:
        d = Decimal(str(v).strip())
    except InvalidOperation:
        fail(field, "Enter a number.")
    if not d.is_finite():
        fail(field, "Enter a number.")
    if lo is not None and d < lo:
        fail(field, "Must not be negative." if lo == 0 else f"Must be {lo} or more.")
    if hi is not None and d > hi:
        fail(field, "That number is too large.")
    return d.quantize(Decimal("0.01")) if hi is not None else d


def day(v, field):
    if v in (None, ""):
        return None
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v).strip())
    except ValueError:
        fail(field, "Enter a valid date as YYYY-MM-DD.")


def choice(v, field, allowed):
    if v not in allowed:
        fail(field, f"Choose one of: {', '.join(map(str, allowed))}.")
    return v


def number(v, field, lo, hi):
    """Finite float within [lo, hi] (coordinates)."""
    if v in (None, ""):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        fail(field, "Enter a number.")
    if f != f or f in (float("inf"), float("-inf")) or not lo <= f <= hi:
        fail(field, f"Must be between {lo} and {hi}.")
    return f


EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
USERNAME = re.compile(r"^[\w.@+-]{1,150}$")
