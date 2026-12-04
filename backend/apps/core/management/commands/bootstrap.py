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

    def handle(self, *args, **opts):
        if MethodologyVersion.objects.exists():
            ensure_all()
        else:
            v = load_methodology()
            self.stdout.write(f"Loaded methodology {v.code}")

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
