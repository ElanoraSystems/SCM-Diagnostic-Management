"""Retention (POPIA minimisation): remove questionnaire data that was started but never submitted, and expired
invitations nobody used. Submitted responses and assessment records are never touched. Run from cron."""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.core.models import AuditLog
from apps.questionnaire.models import Invitation, ResponseSet


class Command(BaseCommand):
    help = "Delete abandoned questionnaire answers (default 90 days) and unused expired invitations (30 days)."

    def add_arguments(self, parser):
        parser.add_argument("--answers-days", type=int, default=90)
        parser.add_argument("--invitation-days", type=int, default=30)

    def handle(self, *args, answers_days, invitation_days, **opts):
        now = timezone.now()
        stale_sets = ResponseSet.objects.filter(status="in_progress", started_at__lt=now - timedelta(days=answers_days))
        n_sets = stale_sets.count()
        stale_sets.delete()
        stale_inv = Invitation.objects.filter(code_expires__lt=now - timedelta(days=invitation_days), response_set__isnull=True)
        n_inv = stale_inv.count()
        stale_inv.delete()
        AuditLog.objects.create(action="retention_purge", model="questionnaire", object_id="-",
                                changes={"abandoned_response_sets": n_sets, "unused_invitations": n_inv})
        self.stdout.write(self.style.SUCCESS(f"Removed {n_sets} abandoned response sets and {n_inv} unused invitations"))
