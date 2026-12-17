"""Create (or reset) a sign-in from the command line, for the first administrators.

    python manage.py create_user a@example.com b@example.com --password 'Your-Initial-Pass' --role methodology_admin

The username is the email address. The password is checked against the normal strength rules and is never stored in the
repository; ask each person to change it under My account after the first sign-in. An existing user is left unchanged
unless --reset is given."""

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email

from apps.core.models import AuditLog, Organisation, User


class Command(BaseCommand):
    help = "Create users (username = email) in the consultancy organisation with a given role and initial password."

    def add_arguments(self, parser):
        parser.add_argument("emails", nargs="+")
        parser.add_argument("--password", required=True)
        parser.add_argument("--role", default="methodology_admin", choices=[r for r, _ in User.Role.choices])
        parser.add_argument("--reset", action="store_true", help="Set the password of a user that already exists.")

    def handle(self, *args, emails, password, role, reset, **opts):
        org = Organisation.objects.filter(kind="consultancy").order_by("pk").first()
        if org is None:
            raise CommandError("No consultancy organisation exists yet.")
        try:
            validate_password(password)
            for e in emails:
                validate_email(e)
        except ValidationError as e:
            raise CommandError(" ".join(e.messages))
        for email in emails:
            email = email.strip()
            user = User.objects.filter(username__iexact=email).first() or User.objects.filter(email__iexact=email).first()
            if user and not reset:
                self.stdout.write(f"{email}: already exists, left unchanged (use --reset to set the password)")
                continue
            if user is None:
                user = User(username=email, email=email, role=role, organisation=org)
                action = "created"
            else:
                action = "password reset"
            user.set_password(password)
            user.save()
            AuditLog.record(None, "create_user_cli", user, {"role": user.role, "action": action})
            self.stdout.write(self.style.SUCCESS(f"{email}: {action} as {user.role}"))
