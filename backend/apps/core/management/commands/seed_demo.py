"""Development data: a consultancy, several fictional clients, users, and a portfolio of engagements at different
maturity levels and workflow stages (see apps/core/demo_data.py).
Refuses to run unless DEBUG is on. Password: DEMO_PASSWORD or the development default below."""

import os

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.assessments import services as s
from apps.core.models import Organisation, User
from apps.methodology.loader import load_methodology
from apps.methodology.models import MethodologyVersion

DIMS = ["SA", "G", "C", "E", "I", "V"]
TF01 = {"D01": [3, 2, 3, 2, 2, 2], "D02": [2, 1, 2, 2, 1, 2], "D03": [2, 1, 2, 1, 1, 2], "D04": [2, 1, 2, 1, 1, 2],
        "D05": [3, 2, 3, 3, 2, 3], "D06": [3, 2, 2, 2, 2, 2], "D07": [3, 1, 3, 3, 2, 2], "D08": [3, 2, 3, 3, 2, 3],
        "D09": [1, 1, 1, 1, 1, 1], "D10": [2, 1, 1, 1, 1, 2], "D11": [3, 3, 3, 3, 2, 3], "D12": [2, 2, 2, 2, 2, 2]}
USERS = [("lee", "engagement_lead"), ("ann", "assessor"), ("rev", "reviewer"), ("admin_m", "methodology_admin")]


def demo_mode():
    """SEED_DEMO_DATA: '1' (also true/yes/on) seeds an empty or demo-only database; 'force' also seeds one that has real
    engagements. Anything else, or unset, means off."""
    v = os.environ.get("SEED_DEMO_DATA", "").strip().lower()
    return "force" if v == "force" else "on" if v in ("1", "true", "yes", "on") else None


class Command(BaseCommand):
    help = "Create demo organisations, users and a scored engagement (development only)."

    @staticmethod
    def check_production_allowed(password):
        """Demo data cannot be removed again (approved snapshots are protected), so outside development it needs an
        explicit opt-in, a strong non-default password, and a database that holds nothing but demo engagements."""
        from django.contrib.auth.password_validation import validate_password
        from django.core.exceptions import ValidationError

        from apps.assessments.models import Engagement
        from apps.core.demo_data import DEMO_NAMES

        if demo_mode() is None:
            raise CommandError("Demo data is off. In development set DJANGO_DEBUG=1; elsewhere set SEED_DEMO_DATA=1 and DEMO_PASSWORD.")  # noqa: E501
        if password == "demo-pass-2026":
            raise CommandError("Set DEMO_PASSWORD to your own strong password: the built-in one is public.")
        try:
            validate_password(password)
        except ValidationError as e:
            raise CommandError("DEMO_PASSWORD was not accepted: " + " ".join(e.messages))
        real = Engagement.objects.exclude(name__in=DEMO_NAMES)
        if real.exists() and demo_mode() != "force":
            raise CommandError(f"Refusing to add demo data: {real.count()} real engagement(s) exist in this database. "
                               "Use a separate demo database, or set SEED_DEMO_DATA=force if this database is disposable.")

    def handle(self, *args, **opts):
        password = os.environ.get("DEMO_PASSWORD", "demo-pass-2026")
        if not settings.DEBUG:
            self.check_production_allowed(password)
        if not MethodologyVersion.objects.exists():
            load_methodology()
        # Staff only see their own organisation's engagements, so demo data must live in the organisation that already
        # exists (the one bootstrap created for your administrator), not in a second one with the same purpose.
        scm = Organisation.objects.filter(kind="consultancy").order_by("pk").first() or Organisation.objects.create(
            name="SCM Management Consulting", kind="consultancy")
        from apps.core.demo_data import adopt_demo_data

        adopt_demo_data(scm, self.stdout.write)
        client, _ = Organisation.objects.get_or_create(name="Demo Recyclers (Pty) Ltd", kind="client", parent=scm)
        users = {}
        for name, role in USERS:
            u, _ = User.objects.get_or_create(username=name, defaults={"role": role, "organisation": scm})
            u.set_password(password)
            u.save()
            users[name] = u
        for name, role in (("client_view", "client_viewer"), ("client_edit", "client_contributor")):
            u, _ = User.objects.get_or_create(username=name, defaults={"role": role, "organisation": client})
            u.set_password(password)
            u.save()
        if not s.Engagement.objects.filter(client=client).exists():
            eng = s.create_engagement(users["lee"], {"name": "Demo Recyclers: baseline diagnostic", "client": client.pk, "tier": 2,
                                                     "segments": ["S2"], "fte": 30, "turnover_zar": "2500000",
                                                     "period_start": "2026-10-01", "period_end": "2026-12-31"})
            eng.assessor = users["ann"]
            eng.save()
            for d, row in TF01.items():
                for dim, score in zip(DIMS, row):
                    s.save_response(users["ann"], eng, f"{d}-{dim}", {"score": score, "grade": "B", "target": 3,
                                                                     "rationale": "Demo data (TF-01)"})
            self.stdout.write(f"Created engagement {eng.reference}")
        from apps.core.demo_data import seed_portfolio

        seed_portfolio(users, scm, self.stdout.write)
        self.stdout.write(self.style.SUCCESS(f"Demo users: {', '.join(u for u, _ in USERS)}, client_view, client_edit, funder_view, view_<client> (one per client)"))
