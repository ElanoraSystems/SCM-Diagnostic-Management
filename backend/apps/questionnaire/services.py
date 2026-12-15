"""Invitation, one-time code login, autosave, computed Part C checks and submission (M18)."""

import re
import hashlib
import secrets
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.core import signing
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied, ValidationError

from apps.assessments import services as asvc
from apps.assessments.models import Evidence, Response
from apps.core import validate as v
from apps.core.models import AuditLog
from apps.core.security import require_role
from apps.delivery import services as dsvc
from apps.delivery.models import KPIObservation, MaterialFlow
from apps.methodology.models import Lookup, Question

from . import content
from .models import Answer, Invitation, ResponseSet

CODE_TTL = timedelta(days=7)
MAX_ATTEMPTS = 5
SESSION_SALT = "participant-session"
SESSION_MAX_AGE = 60 * 60 * 12


def _h(s):
    return hashlib.sha256(s.encode()).hexdigest()


def send_message(channel, destination, text):
    """Email goes through Django's mail backend (console in development, SMTP in production).
    ponytail: SMS and WhatsApp use the same hook; set MESSAGING_PROVIDER to a callable path to send for real."""
    if channel == "email":
        send_mail("Your SCM questionnaire", text, settings.DEFAULT_FROM_EMAIL, [destination])
    else:
        provider = getattr(settings, "MESSAGING_PROVIDER", None)
        if provider:
            from django.utils.module_loading import import_string

            import_string(provider)(channel, destination, text)
        else:
            print(f"[{channel} to {destination}] {text}")  # development fallback


@transaction.atomic
def invite(user, eng, data):
    require_role(user, "assessor", "engagement_lead")
    channel = v.choice(data.get("channel", "email"), "channel", [c for c, _ in Invitation.Channel.choices])
    dest = v.text(data.get("destination"), "destination", 120)
    if not dest:
        raise ValidationError({"destination": "An email address or cellphone number is required."})
    if channel == "email":
        if not v.EMAIL.fullmatch(dest):
            raise ValidationError({"destination": "Enter a valid email address."})
    elif not re.fullmatch(r"\+?[0-9][0-9 ()-]{6,20}", dest):
        raise ValidationError({"destination": "Enter a valid cellphone number, for example +27 82 123 4567."})
    language = data.get("language", "en")
    if language not in languages():
        raise ValidationError({"language": "That language is not available."})
    name = v.text(data.get("name", ""), "name", 120)
    route = data.get("route", "individual")
    if route not in content.ROUTES:
        raise ValidationError({"route": "Unknown route."})
    ben = dsvc.create_beneficiary(user, eng, {"role": data.get("role", "worker"), "full_name": name,
                                              "phone": dest if channel != "email" else "",
                                              "email": dest if channel == "email" else ""})
    token, code = secrets.token_urlsafe(24), f"{secrets.randbelow(10**6):06d}"
    inv = Invitation.objects.create(
        engagement=eng, beneficiary=ben, channel=channel, destination=dest, route=route,
        scope="rapid" if eng.tier == 1 else "standard", language=language,
        token_hash=_h(token), code_hash=_h(code), code_expires=timezone.now() + CODE_TTL, created_by=user)
    link = f"{settings.PUBLIC_URL}/#/p/{token}"
    send_message(channel, dest, f"Your questionnaire is ready: {link}\nYour one-time code is {code}. It expires in 7 days.")
    AuditLog.record(user, "invite", inv, {"channel": channel})
    return inv, (token if settings.DEBUG else None)


def _new_credentials(inv):
    """Only hashes are stored, so a reminder needs a fresh link and code; the old ones stop working."""
    token, code = secrets.token_urlsafe(24), f"{secrets.randbelow(10**6):06d}"
    inv.token_hash, inv.code_hash, inv.attempts = _h(token), _h(code), 0
    inv.code_expires = timezone.now() + CODE_TTL
    inv.save(update_fields=["token_hash", "code_hash", "attempts", "code_expires"])
    return token, code


@transaction.atomic
def resend(user, inv):
    """Reminder or lost code: issue a new link and one-time code through the same channel."""
    require_role(user, "assessor", "engagement_lead")
    if inv.revoked:
        raise ValidationError("This invitation was revoked. Send a new one.")
    rs = getattr(inv, "response_set", None)
    if rs is not None and rs.status == "submitted":
        raise ValidationError("This participant has already submitted.")
    token, code = _new_credentials(inv)
    link = f"{settings.PUBLIC_URL}/#/p/{token}"
    send_message(inv.channel, inv.destination,
                 f"A reminder to complete your questionnaire: {link}\nYour new one-time code is {code}. It expires in 7 days.")
    AuditLog.record(user, "invite_resend", inv, {"channel": inv.channel})
    return (token if settings.DEBUG else None)


def progress_row(inv):
    """What staff need to see per invitation: where the participant is and which parts are done."""
    rs = getattr(inv, "response_set", None)
    qs = questions_for(inv)
    answered = {a.question_id for a in rs.answers.all()} if rs is not None else set()
    parts = []
    for p in content.ROUTES[inv.route]:
        pq = [q for q in qs if q["part"] == p and not q.get("special")]
        if pq:
            parts.append({"part": p, "answered": sum(1 for q in pq if q["id"] in answered), "total": len(pq)})
    if inv.revoked:
        status = "revoked"
    elif rs is not None and rs.status == "submitted":
        status = "submitted"
    elif inv.code_expires < timezone.now():
        status = "expired"
    elif rs is not None and answered:
        status = "in_progress"
    elif rs is not None:
        status = "opened"
    else:
        status = "invited"
    return {"status": status, "name": inv.beneficiary.full_name, "role": inv.beneficiary.role, "parts": parts,
            "answered": sum(p["answered"] for p in parts), "total": sum(p["total"] for p in parts),
            "opened_at": inv.last_used, "submitted_at": getattr(rs, "submitted_at", None),
            "expires": inv.code_expires, "can_resend": status in ("invited", "opened", "in_progress", "expired")}


def start(token, code):
    """Returns (session, error). Failures are returned, not raised: every request is atomic, and raising
    would roll back the failed-attempt counter and defeat the lockout."""
    inv = Invitation.objects.filter(token_hash=_h(token), revoked=False).first()
    if inv is not None and inv.attempts >= MAX_ATTEMPTS and inv.code_expires >= timezone.now():
        return None, "Too many wrong codes, so this link is locked. Ask your officer to send you a new code."
    if inv is None or inv.attempts >= MAX_ATTEMPTS or inv.code_expires < timezone.now():
        return None, "This link is invalid or has expired. Ask your officer for a new one."
    if _h(code) != inv.code_hash:
        inv.attempts += 1
        inv.save(update_fields=["attempts"])
        return None, "That code is not correct."
    inv.last_used, inv.attempts = timezone.now(), 0
    inv.save(update_fields=["last_used", "attempts"])
    ResponseSet.objects.get_or_create(invitation=inv)
    return signing.TimestampSigner(salt=SESSION_SALT).sign(str(inv.pk)), None


def invitation_from_session(token):
    try:
        pk = signing.TimestampSigner(salt=SESSION_SALT).unsign(token, max_age=SESSION_MAX_AGE)
    except signing.BadSignature:
        raise AuthenticationFailed("Session expired. Open your link again.")
    inv = Invitation.objects.filter(pk=pk, revoked=False).select_related("engagement", "beneficiary").first()
    if inv is None:
        raise AuthenticationFailed("Invitation not found.")
    return inv


def question_bank(inv):
    """The questionnaire is data: the questions of the engagement's methodology version, as edited in Settings."""
    return [q.as_dict() for q in Question.objects.filter(version=inv.engagement.methodology, active=True)]


def localize(qn, lang):
    """The question in the participant's language where a translation was entered, else English. Never alters answers."""
    qn = dict(qn)
    t = (qn.pop("_t", None) or {}).get(lang) if lang and lang != "en" else None
    if t:
        if t.get("text"):
            qn["text"] = t["text"]
        if t.get("options") and qn.get("options"):
            qn["options"] = [[v, t["options"].get(str(v)) or lbl] for v, lbl in qn["options"]]
    return qn


def offered_languages(inv):
    """English plus the languages in which at least one question has a translation: no pick that changes nothing."""
    have = set()
    for q in Question.objects.filter(version=inv.engagement.methodology, active=True).exclude(translations={}):
        have.update(k for k, v in (q.translations or {}).items() if v)
    return [c for c in languages() if c == "en" or c in have]


def languages():
    codes = list(Lookup.objects.filter(list_key="language", active=True).values_list("code", flat=True))
    return codes or content.LANGUAGES


CLOSED_PARTS = {"B", "C"}  # their answers update the engagement, which is only possible while it is open for scoring
CLOSED_NOTE = ("This assessment has already been handed to the review team, so the sections about the business and this "
               "month's figures can no longer be added to it and are skipped. Your other answers are still saved.")
CLOSED_ALL = ("This assessment has already been handed to the review team and can no longer take new answers. "
              "Nothing you enter would be saved. Please ask your officer if you need to add something.")


def is_closed(inv):
    return not asvc.editable(inv.engagement)


def questions_for(inv):
    parts = content.ROUTES[inv.route]
    if is_closed(inv):
        parts = [p for p in parts if p not in CLOSED_PARTS]
    out = []
    for qn in question_bank(inv):
        if qn["part"] not in parts:
            continue
        if inv.scope == "rapid" and qn["part"] == "B" and qn.get("indicator") and not qn.get("rapid"):
            continue
        out.append(qn)
    return out


def view(inv, lang=None):
    rs = inv.response_set
    answers = {a.question_id: {"value": a.value, "estimate": a.estimate, "unknown": a.unknown} for a in rs.answers.all()}
    lang = lang or inv.language
    qs = [localize(qn, lang) for qn in questions_for(inv)]
    langs = offered_languages(inv)
    skipped = is_closed(inv) and rs.status != "submitted" and any(p in CLOSED_PARTS for p in content.ROUTES[inv.route])
    return {"closed": skipped and not qs, "notice": (CLOSED_ALL if not qs else CLOSED_NOTE) if skipped else "",
            "version": inv.engagement.methodology.code, "language": lang if lang in langs else "en",
            "languages": [{"code": c, "label": next((r.label for r in Lookup.objects.filter(list_key="language", code=c)), c)} for c in langs],
            "route": inv.route, "status": rs.status, "consent": rs.consent,
            "help_requested": rs.help_requested, "mode": rs.mode, "answers": answers,
            "participant_reference": inv.beneficiary.reference,
            "questions": [{k: v for k, v in qn.items() if k not in ("personal", "_t")} | {"personal": bool(qn.get("personal"))}
                          for qn in qs],
            "progress": {"answered": sum(1 for qn in qs if qn["id"] in answers), "total": len(qs)}}


def give_consent(inv, data):
    if not data.get("agreed"):
        raise ValidationError("Consent is needed before you can continue.")
    rs = inv.response_set
    rs.consent = {"given": True, "at": timezone.now().isoformat(), "language": data.get("language", inv.language),
                  "special_info": bool(data.get("special_info")), "how": "digital"}
    rs.save(update_fields=["consent"])
    inv.beneficiary.consent = rs.consent
    inv.beneficiary.save(update_fields=["consent"])
    return rs


def _clean(qn, value):
    t = qn["type"]
    if value in (None, ""):
        return None
    if t in ("number", "money", "kg"):
        if isinstance(value, (bool, list, dict)):
            raise ValidationError({qn["id"]: "Enter a number."})
        try:
            d = Decimal(str(value).strip())
        except InvalidOperation:
            raise ValidationError({qn["id"]: "Enter a number."})
        if not d.is_finite():
            raise ValidationError({qn["id"]: "Enter a number."})
        if d < 0:
            raise ValidationError({qn["id"]: "Must not be negative."})
        if d > Decimal("999999999999999"):
            raise ValidationError({qn["id"]: "That number is too large."})
        return str(d)
    if t in ("choice", "scale"):
        if value not in [o[0] for o in qn["options"]]:
            raise ValidationError({qn["id"]: "Choose one of the listed answers."})
    if t == "multi":
        if not isinstance(value, list) or any(v not in [o[0] for o in qn["options"]] for v in value):
            raise ValidationError({qn["id"]: "Choose from the listed answers."})
    return value


def save_answers(inv, answers, by="self"):
    """Autosave. Unknown question ids are rejected; special-information answers need consent."""
    if not isinstance(answers, dict) or any(not isinstance(a, dict) for a in answers.values()):
        raise ValidationError({"answers": "Send answers as an object of question id to {value}."})
    rs = inv.response_set
    if rs.status == "submitted":
        raise ValidationError("This questionnaire has been submitted.")
    if not rs.consent.get("given"):
        raise PermissionDenied("Consent is needed before answering.")
    allowed = {qn["id"]: qn for qn in questions_for(inv)}
    if not allowed and is_closed(inv):
        raise ValidationError(CLOSED_ALL)
    for qid, a in answers.items():
        qn = allowed.get(qid)
        if qn is None:
            raise ValidationError({qid: "Unknown question."})
        if qn.get("special") and not rs.consent.get("special_info"):
            continue  # special personal information is stored only with its own consent
        Answer.objects.update_or_create(
            response_set=rs, question_id=qid,
            defaults={"value": _clean(qn, a.get("value")), "estimate": bool(a.get("estimate")),
                      "unknown": bool(a.get("unknown")), "answered_by": by})
    return view(inv)


def request_help(inv):
    rs = inv.response_set
    rs.help_requested = True
    rs.save(update_fields=["help_requested"])


def part_c_checks(vals):
    """Totals computed by the system and the mass-balance / cash checks (never typed by the participant)."""
    def n(k):
        v = vals.get(k)
        return Decimal(str(v)) if v not in (None, "") else None

    out = {"warnings": []}
    mats = sorted({k.split(".")[1] for k in vals if k.startswith("C1.") and k.count(".") == 2})
    for f in ("received", "sold", "sales"):
        vs = [n(f"C1.{m}.{f}") for m in mats]
        out[f"C1_total_{f}"] = str(sum(v for v in vs if v is not None)) if any(v is not None for v in vs) else None
    for m in mats:
        r, s = n(f"C1.{m}.received"), n(f"C1.{m}.sold")
        if r is not None and s is not None and s > r + (n("C2.opening") or 0):
            out["warnings"].append(f"{m}: more sold than received plus opening stock")
    mi = [n(f"C3.in.{k}") for k in ("sales", "collection", "pro", "trading", "grants")]
    mo = [n(f"C3.out.{k}") for k in ("pickers", "wages", "drawings", "transport", "rent", "utilities", "repairs", "ppe",
                                     "disposal", "admin", "other")]
    out["money_in"] = str(sum(v for v in mi if v is not None)) if any(v is not None for v in mi) else None
    out["money_out"] = str(sum(v for v in mo if v is not None)) if any(v is not None for v in mo) else None
    o, rc, sold, res, oth, cl = (n("C2.opening"), n("C2.received"), n("C2.sold"), n("C2.residue"), n("C2.other_out"),
                                 n("C2.closing"))
    if None not in (o, rc, cl) and rc > 0:
        expected = o + rc - (sold or 0) - (res or 0) - (oth or 0)
        out["mass_balance_variance_pct"] = str((expected - cl) / rc * 100)
        if abs((expected - cl) / rc) > Decimal("0.05"):
            out["warnings"].append("Mass balance is out by more than 5% of received material")
    pt, pe, pc = n("C4.paid_total"), n("C4.paid_electronic"), n("C4.paid_cash")
    if None not in (pt, pe, pc) and pe + pc != pt:
        out["warnings"].append("Paid electronically plus paid in cash does not equal total paid")
    return out


@transaction.atomic
def submit(inv):
    rs = inv.response_set
    if rs.status == "submitted":
        return rs
    answered = {a.question_id: a for a in rs.answers.all()}
    missing = [qn["id"] for qn in questions_for(inv)
               if not qn.get("optional") and not qn.get("special") and qn["id"] not in answered]
    if missing:
        raise ValidationError({"missing": missing[:20], "detail": f"{len(missing)} required questions are not answered yet."})
    vals = {k: a.value for k, a in answered.items()}
    ben, eng = inv.beneficiary, inv.engagement
    parts = content.ROUTES[inv.route]
    if "A" in parts:  # personal profile: protected, visible to the programme team only
        prof = {k.split(".", 1)[1]: v for k, v in vals.items() if k.startswith(("A1.", "A2.", "A3.", "A5.", "A9.", "A10."))
                and k not in ("A1.name", "A1.phone", "A1.area")}
        prof["income_baseline"] = _income(vals)
        ben.profile = {**(ben.profile or {}), **{k: v for k, v in prof.items() if v is not None}}
        ben.full_name = vals.get("A1.name") or ben.full_name
        ben.phone = vals.get("A1.phone") or ben.phone
        ben.save()
    if "B" in parts and asvc.editable(eng):
        for r in Response.objects.filter(engagement=eng, indicator__code__in=[
                qn["indicator"] for qn in questions_for(inv) if qn.get("indicator")]):
            code = r.indicator.code
            a = answered.get(f"B2.{code}")
            if a is not None:  # self-report only: the score stays null until the officer verifies
                r.participant_answer = {"answer": a.value, "mode": rs.mode, "at": timezone.now().isoformat(),
                                        "who": ben.reference, "role": ben.role}
                r.save(update_fields=["participant_answer"])
        eng.profile = {**(eng.profile or {}), "questionnaire": {k: v for k, v in vals.items() if k.startswith(("B1.", "D"))}}
        eng.save(update_fields=["profile"])
        # Grade C ceiling: interview evidence, provisional only until verified (5.3).
        ev = Evidence.objects.create(tenant=eng.tenant, client=eng.client, engagement=eng, kind="interview",
                                     title="Participant questionnaire (self-reported)", grade="C", access="restricted",
                                     source=f"{ben.reference} via {rs.mode}")
        ev.responses.set(Response.objects.filter(engagement=eng, participant_answer__isnull=False))
    if "C" in parts and vals.get("C.month") and asvc.editable(eng):
        _store_part_c(eng, vals)
    rs.status, rs.submitted_at = "submitted", timezone.now()
    rs.save()
    AuditLog.record(None, "questionnaire_submitted", rs, {"reference": ben.reference, "mode": rs.mode})
    return rs


def _income(vals):
    try:
        return float(vals["A5.month"]) if vals.get("A5.month") not in (None, "") else None
    except (KeyError, ValueError):
        return None


def _store_part_c(eng, vals):
    period = vals["C.month"][:7] + "-01"
    for key in sorted({k.split(".")[1] for k in vals if k.startswith("C1.") and k.count(".") == 2}):
        r = vals.get(f"C1.{key}.received")
        s = vals.get(f"C1.{key}.sold")
        if r in (None, "") and s in (None, ""):
            continue
        MaterialFlow.objects.update_or_create(
            engagement=eng, period=period, material=key,
            defaults={"tonnes_in": Decimal(str(r or 0)) / 1000, "tonnes_out": Decimal(str(s or 0)) / 1000,
                      "sales_zar": Decimal(str(vals[f"C1.{key}.sales"])) if vals.get(f"C1.{key}.sales") else None,
                      "source_document": "Participant questionnaire"})
    c5 = {k: vals.get(k) for k in vals if k.startswith("C5.")}
    if c5.get("C5.injuries_lost") not in (None, "") and c5.get("C5.hours") not in (None, "", "0"):
        KPIObservation.objects.update_or_create(
            engagement=eng, kpi="ltifr", period=period,
            defaults={"unit": "rate", "direction": "lower", "source": "Participant questionnaire (self-reported)",
                      "actual": Decimal(str(c5["C5.injuries_lost"])) * 200000 / Decimal(str(c5["C5.hours"]))})
