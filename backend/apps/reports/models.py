from django.conf import settings
from django.db import models

from apps.assessments.models import Engagement, Snapshot

User = settings.AUTH_USER_MODEL

TYPES = [("owner", "SMME Owner Feedback Brief"), ("funder", "Funder / Executive Brief"),
         ("investment", "Investment Case"), ("slides", "Executive Slides"), ("full", "Full Diagnostic Report"),
         ("risk", "Risk Assessment & Corrective Action Report"), ("vcam", "VCAM Hand-over Pack"), ("annexure", "Technical Annexure")]
TEMPLATE_VERSION = "1.0"


class Report(models.Model):
    """A rendered report, tied to one approved snapshot so every figure reconciles (12)."""

    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="reports")
    snapshot = models.ForeignKey(Snapshot, on_delete=models.PROTECT, related_name="reports")
    type = models.CharField(max_length=10, choices=TYPES)
    template_version = models.CharField(max_length=10, default=TEMPLATE_VERSION)
    status = models.CharField(max_length=12, default="draft")  # draft | approved | superseded
    docx_path = models.CharField(max_length=300, blank=True)
    pdf_path = models.CharField(max_length=300, blank=True)
    docx_sha256 = models.CharField(max_length=64, blank=True)
    pdf_sha256 = models.CharField(max_length=64, blank=True)
    pptx_path = models.CharField(max_length=300, blank=True)  # the slide deck only
    pptx_sha256 = models.CharField(max_length=64, blank=True)
    narrative_edits = models.JSONField(default=list, blank=True)  # [{section, text, by, at}]
    generated_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    approved_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
