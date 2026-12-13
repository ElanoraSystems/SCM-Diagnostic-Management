"""Engagements, assessment responses, evidence, gates and the review workflow (M04-M08)."""

import hashlib

from django.conf import settings
from django.core.files.storage import default_storage
from django.core.validators import MaxValueValidator
from django.db import models

from apps.core.models import Organisation
from apps.core.tenancy import TenantModel
from apps.methodology.models import Gate, Indicator, MethodologyVersion

User = settings.AUTH_USER_MODEL


class Status(models.TextChoices):
    DRAFT = "draft", "Draft"
    SUBMITTED = "submitted", "Submitted"
    TECHNICAL_REVIEW = "technical_review", "Technical review"
    RETURNED = "returned", "Returned"
    APPROVED = "approved", "Approved"
    PUBLISHED = "published", "Published"
    SUPERSEDED = "superseded", "Superseded"


class Engagement(TenantModel):
    """One assessment of one client for one period (spec ED-01)."""

    class Tier(models.IntegerChoices):
        RAPID = 1, "Tier 1 Rapid Screen"
        STANDARD = 2, "Tier 2 Standard Diagnostic"
        DEEP = 3, "Tier 3 Deep-dive"

    name = models.CharField(max_length=200)
    reference = models.CharField(max_length=40, blank=True, db_index=True)  # assessment ref, e.g. E-26-000045-7-R1
    enterprise_ref = models.CharField(max_length=30, blank=True)
    tier = models.IntegerField(choices=Tier.choices, default=Tier.STANDARD)
    segments = models.JSONField(default=list, blank=True)  # e.g. ["S2"]
    sector = models.CharField(max_length=100, default="Community, Social and Personal Services")
    size_class = models.CharField(max_length=10, blank=True)
    size_provisional = models.BooleanField(default=True)
    fte = models.PositiveIntegerField(null=True, blank=True)
    turnover_zar = models.DecimalField(max_digits=16, decimal_places=2, null=True, blank=True)
    funding_requested_zar = models.DecimalField(max_digits=16, decimal_places=2, null=True, blank=True)
    period_start = models.DateField(null=True, blank=True)
    period_end = models.DateField(null=True, blank=True)
    scope = models.TextField(blank=True)
    # Is the business trading today, and how do we know? "Inspected" means the assessment team saw it; "reported" means the owner said so.
    TRADING = (("", "Not recorded"), ("not_started", "Not yet trading"), ("trial", "Trial trading"), ("trading", "Trading"),
               ("paused", "Paused"), ("closed", "Closed"))
    # What the assessment is for. "funding": gates, funding readiness and funder reports apply. "risk": a risk and maturity
    # audit with no funding decision, so those parts are left out.
    PURPOSES = (("funding", "Funding decision and risk (full)"), ("risk", "Risk and maturity only (no funding decision)"))
    purpose = models.CharField(max_length=10, choices=PURPOSES, default="funding")
    trading_status = models.CharField(max_length=12, choices=TRADING, blank=True, default="")
    trading_basis = models.CharField(max_length=10, blank=True, default="")  # reported | inspected
    trading_as_at = models.DateField(null=True, blank=True)
    profile = models.JSONField(default=dict, blank=True)  # legal form, registrations, ownership, materials, contracts
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    revision = models.PositiveIntegerField(default=1)
    methodology = models.ForeignKey(MethodologyVersion, on_delete=models.PROTECT, related_name="+")
    assessor = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    reviewer = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    lead = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    funders = models.ManyToManyField(Organisation, blank=True, related_name="funded_engagements")
    owner_consents_annexures = models.BooleanField(default=False)
    # Off for pure advisory work. On when SCM also follows delivery (plans, KPIs, baseline, re-assessments, imports).
    tracking_enabled = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name


class Site(models.Model):
    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="sites")
    name = models.CharField(max_length=200)
    address = models.CharField(max_length=300, blank=True)
    lat = models.FloatField(null=True, blank=True)
    lon = models.FloatField(null=True, blank=True)
    municipality = models.CharField(max_length=120, blank=True)  # matched to a supply area in the market module
    district = models.CharField(max_length=120, blank=True)
    geocode_grade = models.CharField(max_length=1, blank=True)  # A street address, B village or suburb, C nearest town (about 10 km)


class Response(models.Model):
    """Score for one indicator (spec AssessmentResponse). Missing score is NULL, never zero."""

    class Grade(models.TextChoices):
        A = "A", "A"
        B = "B", "B"
        C = "C", "C"
        D = "D", "D"

    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="responses")
    indicator = models.ForeignKey(Indicator, on_delete=models.PROTECT, related_name="+")
    score = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MaxValueValidator(5)])
    grade = models.CharField(max_length=1, choices=Grade.choices, blank=True)
    rationale = models.TextField(blank=True)
    target = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MaxValueValidator(5)])
    not_applicable = models.BooleanField(default=False)
    na_rationale = models.TextField(blank=True)
    na_approved_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    red_flag = models.BooleanField(default=False)
    red_flag_note = models.TextField(blank=True)
    participant_answer = models.JSONField(null=True, blank=True)  # self-report from the questionnaire (M18)
    assessor = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    revision = models.PositiveIntegerField(default=1)  # optimistic concurrency
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["engagement", "indicator"], name="uniq_response")]

    @property
    def na_effective(self):
        """Only approved N/A exclusions leave the domain (6.1)."""
        return self.not_applicable and self.na_approved_by_id is not None


class Evidence(TenantModel):
    class Access(models.TextChoices):
        OPEN = "open", "Open"
        CONFIDENTIAL = "confidential", "Confidential"
        RESTRICTED = "restricted", "Restricted (personal data)"

    class Kind(models.TextChoices):
        DOCUMENT = "document", "Document"
        OBSERVATION = "observation", "Observation"
        INTERVIEW = "interview", "Interview"
        PHOTO = "photo", "Photo"
        RECORD = "record", "System record"
        IMPORT = "import", "Imported"

    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="evidence")
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.DOCUMENT)
    title = models.CharField(max_length=200)
    source = models.CharField(max_length=200, blank=True)
    evidence_date = models.DateField(null=True, blank=True)
    location_ref = models.CharField(max_length=200, blank=True)
    grade = models.CharField(max_length=1, choices=Response.Grade.choices, default="C")
    access = models.CharField(max_length=15, choices=Access.choices, default=Access.CONFIDENTIAL)
    file_name = models.CharField(max_length=255, blank=True)
    file_path = models.CharField(max_length=300, blank=True)  # storage name: "<sha256>/<filename>"
    sha256 = models.CharField(max_length=64, blank=True)
    size = models.BigIntegerField(default=0)
    content_type = models.CharField(max_length=100, blank=True)
    gps_lat = models.FloatField(null=True, blank=True)
    gps_lon = models.FloatField(null=True, blank=True)
    captured_at = models.DateTimeField(null=True, blank=True)
    caption = models.CharField(max_length=300, blank=True)  # what the picture shows, printed under it as a photo plate
    plate = models.BooleanField(default=False)  # put this photo in generated reports (open images only)
    verified = models.BooleanField(default=False)
    verified_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    scan_status = models.CharField(max_length=12, default="clean")  # clean | rejected
    responses = models.ManyToManyField(Response, blank=True, related_name="evidence")
    uploaded_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    def store(self, upload):
        """Hash and store the bytes via the configured backend (database now, S3 later)."""
        data = upload.read()
        self.sha256 = hashlib.sha256(data).hexdigest()
        self.size = len(data)
        upload.seek(0)
        self.file_name = upload.name
        self.file_path = default_storage.save(upload.name, upload)
        self.content_type = getattr(upload, "content_type", "") or ""


class GateResult(models.Model):
    class State(models.TextChoices):
        PENDING = "pending", "Pending"
        PASS = "pass", "Pass"
        CONDITIONAL = "conditional", "Remediable with condition"
        FAIL = "fail", "Fail"

    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="gates")
    gate = models.ForeignKey(Gate, on_delete=models.PROTECT, related_name="+")
    status = models.CharField(max_length=12, choices=State.choices, default=State.PENDING)
    condition_text = models.TextField(blank=True)
    due_date = models.DateField(null=True, blank=True)
    closure_note = models.TextField(blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    evidence = models.ManyToManyField(Evidence, blank=True, related_name="gates")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["engagement", "gate"], name="uniq_gate_result")]


class ReviewEvent(models.Model):
    """Append-only workflow history."""

    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="events")
    revision = models.PositiveIntegerField()
    from_status = models.CharField(max_length=20)
    to_status = models.CharField(max_length=20)
    by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    comment = models.TextField(blank=True)
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["at", "id"]


class ReviewComment(models.Model):
    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="comments")
    indicator_code = models.CharField(max_length=10, blank=True)
    author = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    text = models.TextField()
    resolved = models.BooleanField(default=False)
    resolved_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    at = models.DateTimeField(auto_now_add=True)


class Snapshot(models.Model):
    """Immutable record of everything approved, taken at approval. Reports render from this only."""

    engagement = models.ForeignKey(Engagement, on_delete=models.PROTECT, related_name="snapshots")
    revision = models.PositiveIntegerField()
    data = models.JSONField()
    final = models.BooleanField(default=False)  # False = provisional publication (limitations stated)
    superseded = models.BooleanField(default=False)
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if self.pk:
            old = Snapshot.objects.get(pk=self.pk)
            if old.data != self.data or old.revision != self.revision:
                raise ValueError("Approved snapshots are immutable")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Approved snapshots cannot be deleted")
