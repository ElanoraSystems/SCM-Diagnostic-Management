"""Participant self-service questionnaire (M18)."""

from django.conf import settings
from django.db import models

from apps.assessments.models import Engagement
from apps.delivery.models import Beneficiary

User = settings.AUTH_USER_MODEL


class Invitation(models.Model):
    """One participant's access. Only hashes of the link token and the one-time code are stored."""

    class Channel(models.TextChoices):
        EMAIL = "email", "Email"
        SMS = "sms", "SMS"
        WHATSAPP = "whatsapp", "WhatsApp"

    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="invitations")
    beneficiary = models.ForeignKey(Beneficiary, on_delete=models.CASCADE, related_name="invitations")
    channel = models.CharField(max_length=10, choices=Channel.choices)
    destination = models.CharField(max_length=200)
    route = models.CharField(max_length=30, default="individual")  # individual | member | business | individual_business
    scope = models.CharField(max_length=10, default="standard")  # standard | rapid (Rapid Screen shows G and E only)
    language = models.CharField(max_length=5, default="en")
    token_hash = models.CharField(max_length=64, unique=True)
    code_hash = models.CharField(max_length=64)
    code_expires = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    revoked = models.BooleanField(default=False)
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    last_used = models.DateTimeField(null=True, blank=True)


class ResponseSet(models.Model):
    class Mode(models.TextChoices):
        SELF = "self", "Self-service"
        ASSISTED = "assisted", "Assisted by an officer"

    invitation = models.OneToOneField(Invitation, on_delete=models.CASCADE, related_name="response_set")
    mode = models.CharField(max_length=10, choices=Mode.choices, default=Mode.SELF)
    help_requested = models.BooleanField(default=False)
    consent = models.JSONField(default=dict, blank=True)  # given, at, language, special_info
    status = models.CharField(max_length=12, default="in_progress")  # in_progress | submitted
    started_at = models.DateTimeField(auto_now_add=True)
    submitted_at = models.DateTimeField(null=True, blank=True)


class Answer(models.Model):
    response_set = models.ForeignKey(ResponseSet, on_delete=models.CASCADE, related_name="answers")
    question_id = models.CharField(max_length=60)
    value = models.JSONField(null=True)
    estimate = models.BooleanField(default=False)  # "E" next to a figure
    unknown = models.BooleanField(default=False)  # "?"
    answered_by = models.CharField(max_length=10, default="self")  # self | officer
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["response_set", "question_id"], name="uniq_answer")]
