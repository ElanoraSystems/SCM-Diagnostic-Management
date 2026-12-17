"""Remove the seeded sample engagements and dummy test logins, keeping the methodology (indicators, rules, gates,
questions, versions) and everything else untouched. Dry run by default: nothing is deleted without --yes.

    python manage.py purge_demo                 # show what would go
    python manage.py purge_demo --yes           # delete the sample engagements, their sample client companies, the dummy logins
    python manage.py purge_demo --all-engagements --yes   # delete EVERY engagement (use before the first real one)
    python manage.py purge_demo --keep-users --yes        # leave the dummy logins alone

Take a backup first (`python manage.py backup_db`). Also remove SEED_DEMO_DATA and DEMO_PASSWORD from the
environment, otherwise the sample data is seeded again at the next start."""

import os

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.assessments.models import Engagement, Snapshot
from apps.core.demo_data import DEMO_NAMES, DEMO_USERS
from apps.core.models import AuditLog, Organisation, User
from apps.delivery.models import Beneficiary, DevelopmentPlan, LockedBaseline
from apps.reports.models import Report


class Command(BaseCommand):
    help = "Delete the seeded sample engagements and dummy logins (dry run unless --yes). Methodology is never touched."

    def add_arguments(self, parser):
        parser.add_argument("--yes", action="store_true", help="Actually delete (otherwise only report).")
        parser.add_argument("--all-engagements", action="store_true", help="Delete every engagement, not only the seeded samples.")
        parser.add_argument("--keep-users", action="store_true", help="Do not delete the dummy logins.")

    def handle(self, *args, yes, all_engagements, keep_users, **opts):
        engs = Engagement.objects.all() if all_engagements else Engagement.objects.filter(name__in=DEMO_NAMES)
        eng_ids = list(engs.values_list("pk", flat=True))
        client_ids = set(engs.values_list("client_id", flat=True))

        protected = {u.lower() for u in [os.environ.get("BOOTSTRAP_ADMIN_USERNAME", "").strip()] if u}
        users = [] if keep_users else list(
            User.objects.filter(username__in=DEMO_USERS, is_superuser=False).exclude(username__iexact="")
            .exclude(username__in=[p for p in protected]))
        if not keep_users:  # the per-client demo viewers (view_<client>) of the sample client companies
            users += list(User.objects.filter(username__startswith="view_", organisation_id__in=client_ids, is_superuser=False))
        kept = [u for u in DEMO_USERS if u.lower() in protected]

        self.stdout.write(f"Engagements to delete ({len(eng_ids)}):")
        for name in engs.values_list("name", flat=True):
            self.stdout.write(f"  - {name}")
        self.stdout.write(f"Logins to delete ({len(users)}): {', '.join(u.username for u in users) or 'none'}")
        if kept:
            self.stdout.write(f"Kept (is the BOOTSTRAP administrator): {', '.join(kept)}")
        if not yes:
            self.stdout.write(self.style.WARNING("Dry run. Nothing deleted. Re-run with --yes to apply."))
            return

        if not all_engagements and not eng_ids and not users:
            self.stdout.write("Nothing to remove.")
            return

        with transaction.atomic():
            # Approved snapshots, reports and baselines are protected from deletion in normal use. A purge is the one
            # deliberate exception, so remove them with queryset deletes (which bypass the per-record guards), children first.
            Report.objects.filter(engagement_id__in=eng_ids).delete()
            DevelopmentPlan.objects.filter(engagement_id__in=eng_ids).delete()
            LockedBaseline.objects.filter(engagement_id__in=eng_ids).delete()
            Snapshot.objects.filter(engagement_id__in=eng_ids).delete()
            Engagement.objects.filter(pk__in=eng_ids).delete()

            n_users = 0
            for u in users:
                u.delete()
                n_users += 1
            # Sample client companies, only once nothing else uses them.
            n_orgs = 0
            for org in Organisation.objects.filter(pk__in=client_ids, kind="client"):
                if not org.users.exists() and not Engagement.objects.filter(client=org).exists() \
                        and not Organisation.objects.filter(parent=org).exists():
                    if Beneficiary.objects.filter(client=org).exists():
                        if all_engagements:  # may be real people on a real client: leave the company in place
                            continue
                        Beneficiary.objects.filter(client=org).delete()  # sample participants register of a sample company
                    org.delete()
                    n_orgs += 1

            AuditLog.objects.create(action="purge_demo", model="core", object_id="-", changes={
                "engagements": len(eng_ids), "client_companies": n_orgs, "users": n_users, "all_engagements": all_engagements})
        self.stdout.write(self.style.SUCCESS(
            f"Deleted {len(eng_ids)} engagement(s), {n_orgs} client company(ies), {n_users} login(s). Methodology untouched."))
