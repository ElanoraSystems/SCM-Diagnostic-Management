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
    is_default = models.BooleanField(default=False, help_text="Used for new engagements; exactly one version should be the default.")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    effective_from = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    # Programme Edition only: the authorisations a host site can hold and the barriers it can face, as
    # {"authorisations": [{"code", "label"}], "barriers": [{"code", "label"}]}. Empty means the built-in defaults.
    programme_config = models.JSONField(default=dict, blank=True)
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
    participant_name = models.CharField(max_length=150, blank=True, help_text="Plain-language name shown to participants and owners.")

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
    active = models.BooleanField(default=True)  # inactive indicators drop out of new and in-progress assessments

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
    active = models.BooleanField(default=True)  # inactive gates are not created for new engagements and are ignored in calculations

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


class Question(models.Model):
    """One participant questionnaire question, versioned with the methodology and editable in Settings.
    Questions with an `indicator_code` are the participant-facing wording of that indicator (Part B2)."""

    class Type(models.TextChoices):
        TEXT = "text", "Text"
        NUMBER = "number", "Number"
        MONEY = "money", "Money (R)"
        KG = "kg", "Weight (kg)"
        DATE = "date", "Date"
        CHOICE = "choice", "Choose one"
        SCALE = "scale", "Scale (one answer per row)"
        MULTI = "multi", "Choose several"

    version = models.ForeignKey(MethodologyVersion, on_delete=models.CASCADE, related_name="+")
    code = models.CharField(max_length=60)
    part = models.CharField(max_length=1)  # A-F; Part G is officer-only and never served
    section = models.CharField(max_length=120)
    type = models.CharField(max_length=10, choices=Type.choices)
    text = models.CharField(max_length=400)
    options = models.JSONField(default=list, blank=True)  # [[value, label], ...]
    unit = models.CharField(max_length=20, blank=True)
    optional = models.BooleanField(default=False)
    special = models.BooleanField(default=False)  # special personal information: needs its own consent
    personal = models.BooleanField(default=False)
    estimate = models.BooleanField(default=False)  # the participant may flag a figure as an estimate
    # Optional wording per language: {"zu": {"text": "...", "options": {"yes": "Yebo"}}}. English is the question itself.
    translations = models.JSONField(default=dict, blank=True)
    long = models.BooleanField(default=False)
    indicator_code = models.CharField(max_length=10, blank=True)
    rapid = models.BooleanField(default=False)  # shown in a Rapid Screen
    order = models.PositiveIntegerField(default=0)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["version", "code"], name="uniq_question")]
        ordering = ["order", "id"]

    def as_dict(self):
        d = {"_t": self.translations or {}, "id": self.code, "part": self.part, "section": self.section, "type": self.type, "text": self.text,
             "options": self.options, "unit": self.unit, "optional": self.optional, "special": self.special,
             "personal": self.personal, "estimate": self.estimate, "long": self.long}
        if self.indicator_code:
            d.update(indicator=self.indicator_code, rapid=self.rapid)
        return d


class Lookup(models.Model):
    """Editable reference lists that feed dropdowns across the app (evidence types, materials, roles, languages)."""

    list_key = models.CharField(max_length=40)
    code = models.CharField(max_length=60)
    label = models.CharField(max_length=120)
    order = models.PositiveIntegerField(default=0)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["list_key", "code"], name="uniq_lookup")]
        ordering = ["list_key", "order", "label"]


class KPIDefinition(models.Model):
    """The KPI dictionary (spec 7.4) as data, so KPIs can be added or retired without a release."""

    code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=120)
    unit = models.CharField(max_length=20, blank=True)
    direction = models.CharField(max_length=10, default="higher")  # higher | lower | zero
    indicators = models.JSONField(default=list, blank=True)  # indicator codes the KPI evidences
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
