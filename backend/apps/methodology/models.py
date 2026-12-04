"""Versioned methodology configuration (spec M02, LR-01). Nothing here is hard-coded in
the engine: weights, bands, gates, size classes and the legal register are data, and a
new version never alters the version an old assessment used."""

from django.conf import settings
from django.db import models


class MethodologyVersion(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PROVISIONAL = "provisional", "Provisional (awaiting SCM sign-off)"
        APPROVED = "approved", "Approved"
        SUPERSEDED = "superseded", "Superseded"

    code = models.CharField(max_length=20, unique=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    effective_from = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Methodology {self.code} ({self.status})"


class _Versioned(models.Model):
    version = models.ForeignKey(MethodologyVersion, on_delete=models.CASCADE, related_name="+")

    class Meta:
        abstract = True


class Dimension(_Versioned):
    code = models.CharField(max_length=4)
    name = models.CharField(max_length=100)
    weight = models.DecimalField(max_digits=5, decimal_places=2)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["version", "code"], name="uniq_dimension")]

    def __str__(self):
        return f"{self.code} {self.name}"


class Domain(_Versioned):
    code = models.CharField(max_length=3)
    name = models.CharField(max_length=150, help_text="Placeholder until reconciled to SCM-CBOK Chapter 4.")
    official_name = models.CharField(max_length=150, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["version", "code"], name="uniq_domain")]
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} {self.name}"


class Indicator(_Versioned):
    class Status(models.TextChoices):
        PROVISIONAL = "provisional", "Provisional"
        APPROVED = "approved", "Approved"

    domain = models.ForeignKey(Domain, on_delete=models.CASCADE, related_name="indicators")
    dimension = models.ForeignKey(Dimension, on_delete=models.CASCADE, related_name="indicators")
    code = models.CharField(max_length=10)  # e.g. D05-I
    title = models.CharField(max_length=300)
    question = models.TextField(blank=True)
    weight = models.DecimalField(max_digits=5, decimal_places=2)
    critical = models.BooleanField(default=False)
    rapid_screen = models.BooleanField(default=False)
    fri_member = models.BooleanField(default=False)
    anchors = models.JSONField(default=list)  # six entries: score 0-5, label, description
    evidence_checklist = models.JSONField(default=list)
    overlaps_excluded = models.TextField(blank=True)
    translations = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PROVISIONAL)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["version", "code"], name="uniq_indicator")]
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} {self.title}"


class ClassificationBand(_Versioned):
    """Half-open band [lower, next lower); the last band runs to 100 inclusive."""

    name = models.CharField(max_length=50)
    lower = models.DecimalField(max_digits=5, decimal_places=1)
    horizon = models.CharField(max_length=50)
    meaning = models.TextField()

    class Meta:
        ordering = ["lower"]


class Gate(_Versioned):
    code = models.CharField(max_length=4)
    name = models.CharField(max_length=100)
    test = models.TextField()
    typical_evidence = models.TextField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["version", "code"], name="uniq_gate")]
        ordering = ["code"]


class SizeThreshold(_Versioned):
    class SizeClass(models.TextChoices):
        MICRO = "micro", "Micro"
        SMALL = "small", "Small"
        MEDIUM = "medium", "Medium"

    sector = models.CharField(max_length=100)
    size_class = models.CharField(max_length=10, choices=SizeClass.choices)
    max_fte = models.PositiveIntegerField()
    max_turnover_zar = models.DecimalField(max_digits=16, decimal_places=2)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["version", "sector", "size_class"], name="uniq_size_threshold")
        ]


class Segment(_Versioned):
    code = models.CharField(max_length=3)
    name = models.CharField(max_length=100)
    profile = models.TextField()
    emphasis = models.TextField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["version", "code"], name="uniq_segment")]
        ordering = ["code"]


class LegalRegisterEntry(_Versioned):
    """Seeded as 'unreviewed'; final publication is blocked until a reviewer signs off."""

    class ReviewStatus(models.TextChoices):
        UNREVIEWED = "unreviewed", "Unreviewed"
        REVIEWED = "reviewed", "Reviewed"

    instrument = models.CharField(max_length=400)
    relevance = models.TextField()
    linked = models.CharField(max_length=200, blank=True)
    status = models.CharField(max_length=200)
    review_status = models.CharField(
        max_length=12, choices=ReviewStatus.choices, default=ReviewStatus.UNREVIEWED
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
