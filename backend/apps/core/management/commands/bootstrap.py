"""First-start setup, safe to run on every deploy: load the methodology if the database is empty, and create the
first administrator from BOOTSTRAP_* environment variables if that user does not exist yet. It never resets an
existing user's password, so remove BOOTSTRAP_ADMIN_PASSWORD from the environment after the first sign-in."""

import os

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand

from apps.core.models import Organisation, User
from apps.methodology.loader import load_methodology
from apps.methodology.models import MethodologyVersion
from apps.methodology.seeding import ensure_all


class Command(BaseCommand):
    help = "Load the methodology on first start and create the first administrator from BOOTSTRAP_* variables."

    def maybe_seed_demo(self):
        """Optional demo portfolio for a demo deployment: only with SEED_DEMO_DATA=1, never blocks start-up."""
        from .seed_demo import demo_mode

        if demo_mode() is None:
            raw = os.environ.get("SEED_DEMO_DATA")
            self.stdout.write("Demo data: off (SEED_DEMO_DATA is not set)" if raw is None else
                              f"Demo data: off (SEED_DEMO_DATA={raw!r} is not understood; use 1 or force)")
            return
        self.stdout.write("Demo data: SEED_DEMO_DATA is on, seeding")
        from django.core.management import call_command
        from django.core.management.base import CommandError

        try:
            call_command("seed_demo", stdout=self.stdout)
        except CommandError as e:  # keep the service up; the reason is in the deploy log
            self.stderr.write(f"Demo data not seeded: {e}")

    def handle(self, *args, **opts):
        if MethodologyVersion.objects.exists():
            ensure_all()
        else:
            v = load_methodology()
            self.stdout.write(f"Loaded methodology {v.code}")

        self.maybe_seed_demo()
        username = os.environ.get("BOOTSTRAP_ADMIN_USERNAME", "").strip()
        password = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD", "")
        if not (username and password):
            self.stdout.write("No BOOTSTRAP_ADMIN_USERNAME / BOOTSTRAP_ADMIN_PASSWORD set: skipping administrator setup")
            return
        if User.objects.filter(username__iexact=username).exists():
            self.stdout.write(f"Administrator {username} already exists: left unchanged")
            return
        try:
            validate_password(password)
        except ValidationError as e:  # warn and keep the service up so the variable can be corrected
            self.stderr.write(f"BOOTSTRAP_ADMIN_PASSWORD was not accepted ({' '.join(e.messages)}); administrator not created")
            return
        org = Organisation.objects.filter(kind="consultancy").first() or Organisation.objects.create(
            name=os.environ.get("BOOTSTRAP_ORG_NAME", "").strip() or "SCM Management Consulting", kind="consultancy")
        User.objects.create_user(username, email=os.environ.get("BOOTSTRAP_ADMIN_EMAIL", ""), password=password,
                                 role="methodology_admin", organisation=org)
        self.stdout.write(self.style.SUCCESS(f"Created administrator {username} for {org.name}"))
