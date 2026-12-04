"""Roles, upload checks and POPIA masking shared by every module (M17, spec 11.3)."""

import re

from django.conf import settings
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.throttling import AnonRateThrottle

STAFF_ROLES = {"assessor", "reviewer", "engagement_lead", "methodology_admin"}
ALLOWED_UPLOADS = {  # extension -> leading bytes the real file must start with (None = text, no check)
    ".pdf": b"%PDF", ".png": b"\x89PNG", ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff",
    ".docx": b"PK", ".xlsx": b"PK", ".csv": None, ".txt": None,
}
EICAR = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR"


class LoginThrottle(AnonRateThrottle):
    scope = "login"


def is_staff(user):
    org = getattr(user, "organisation", None)
    return bool(user.is_authenticated and user.role in STAFF_ROLES and org and org.kind == "consultancy")


def require_role(user, *roles):
    if not (is_staff(user) and user.role in roles):
        raise PermissionDenied("Your role cannot perform this action.")


def require_staff(user):
    if not is_staff(user):
        raise PermissionDenied("Staff only.")


def check_upload(upload):
    """Reject by extension, size and file signature; mark infected test signatures.
    ponytail: signature check only; plug a real scanner (ClamAV) in here when deployed."""
    ext = "." + upload.name.rsplit(".", 1)[-1].lower() if "." in upload.name else ""
    if ext not in ALLOWED_UPLOADS:
        raise ValidationError(f"File type {ext or '(none)'} is not allowed.")
    if upload.size > settings.MAX_EVIDENCE_BYTES:
        raise ValidationError("File is too large.")
    head = upload.read(2048)
    upload.seek(0)
    magic = ALLOWED_UPLOADS[ext]
    if magic and not head.startswith(magic):
        raise ValidationError("File content does not match its extension.")
    if EICAR in head or EICAR in upload.read():
        upload.seek(0)
        raise ValidationError("File failed the malware scan.")
    upload.seek(0)


PERSONAL_KEYS = re.compile(r"(id_number|phone|cell|email|name|address|photo|signature|dob|birth)", re.I)


def mask(value):
    """Mask personal fields in exports to client and funder audiences (11.3)."""
    if isinstance(value, dict):
        return {k: ("***" if PERSONAL_KEYS.search(k) and v not in (None, "") else mask(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [mask(v) for v in value]
    return value
