"""System-generated reference numbers: {TYPE}-{YY}-{SEQUENCE}-{CHECK} (docs/QUESTIONNAIRE_REVISIONS.md s4).
Types: P participant, E enterprise, G programme. An assessment reference is the enterprise reference plus -R{round}."""

from datetime import date

from django.db import transaction

from .models import RefCounter


def luhn_check(digits: str) -> int:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2 == 0:  # the check digit will sit to the right of this number, so double from the right
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return (10 - total % 10) % 10


def next_ref(kind: str, today: date | None = None) -> str:
    yy = (today or date.today()).year % 100
    with transaction.atomic():
        counter, _ = RefCounter.objects.select_for_update().get_or_create(kind=kind, year=yy)
        counter.last += 1
        counter.save(update_fields=["last"])
    seq = f"{counter.last:06d}"
    return f"{kind}-{yy:02d}-{seq}-{luhn_check(f'{yy:02d}{seq}')}"


def is_valid_ref(ref: str) -> bool:
    try:
        kind, yy, seq, chk = ref.split("-")[:4]
        return kind in {"P", "E", "G"} and len(seq) == 6 and luhn_check(yy + seq) == int(chk)
    except ValueError:
        return False
