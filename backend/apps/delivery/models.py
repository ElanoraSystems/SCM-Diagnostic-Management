"""Findings, root causes, management responses, interventions, KPIs, material flow, VCAM plans,
beneficiaries and integrations (M10-M12, M14, M15)."""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.assessments.models import Engagement, Evidence, Snapshot
from apps.core.tenancy import TenantModel
from apps.methodology.models import MethodologyVersion

User = settings.AUTH_USER_MODEL
STAGES = [(2, "Stage 2 Capability development"), (3, "Stage 3 Strategy and tactical plan"),
          (4, "Stage 4 Operational resource enablement"), (5, "Stage 5 Performance enhancement")]


class Finding(models.Model):
    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="findings")
    title = models.CharField(max_length=300)
    symptom = models.TextField()
    indicator_codes = models.JSONField(default=list, blank=True)
    implication = models.TextField(blank=True)
    severity = models.CharField(max_length=10, default="medium")
    shared = models.BooleanField(default=False)  # visible to client contributors for a management response
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)


class RootCause(models.Model):
    """Causality rule (6.6): hypothesis, evidence both ways, a validation test and result, reviewer approval."""

    class State(models.TextChoices):
        HYPOTHESIS = "hypothesis", "Hypothesis"
        VALIDATED = "validated", "Validated"
        REJECTED = "rejected", "Rejected"

    finding = models.ForeignKey(Finding, on_delete=models.CASCADE, related_name="causes")
    hypothesis = models.TextField()
    why_chain = models.JSONField(default=list, blank=True)  # Five Whys
    supporting = models.TextField(blank=True)
    contradicting = models.TextField(blank=True)
    validation_test = models.TextField(blank=True)
    validation_result = models.TextField(blank=True)
    status = models.CharField(max_length=12, choices=State.choices, default=State.HYPOTHESIS)
    reviewer = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    approved_at = models.DateTimeField(null=True, blank=True)
    evidence = models.ManyToManyField(Evidence, blank=True, related_name="+")


class ManagementResponse(models.Model):
    """Client's response to a finding. Append-only versions; never changes scores (addition to spec)."""

    class Stance(models.TextChoices):
        AGREE = "agree", "Agree"
        DISAGREE = "disagree", "Disagree"
        PARTIAL = "partial", "Partially agree"

    class Review(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"
        QUERIED = "queried", "Queried"
        REJECTED = "rejected", "Rejected"

    finding = models.ForeignKey(Finding, on_delete=models.CASCADE, related_name="responses")
    version = models.PositiveIntegerField()
    stance = models.CharField(max_length=10, choices=Stance.choices)
    text = models.TextField()
    committed_action = models.TextField(blank=True)
    owner = models.CharField(max_length=200, blank=True)
    due_date = models.DateField(null=True, blank=True)
    by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    at = models.DateTimeField(auto_now_add=True)
    review = models.CharField(max_length=10, choices=Review.choices, default=Review.PENDING)
    review_reason = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["version"]


class ActionTemplate(models.Model):
    """Versioned rule/candidate action (spec 8). 72 x 6 generic entries plus the Exhibit 18 seed rules."""

    methodology = models.ForeignKey(MethodologyVersion, on_delete=models.CASCADE, related_name="+")
    code = models.CharField(max_length=30)
    indicator_code = models.CharField(max_length=10)
    level_min = models.PositiveSmallIntegerField(default=0)
    level_max = models.PositiveSmallIntegerField(default=5)
    trigger = models.TextField(blank=True)
    investigate = models.TextField(blank=True)
    action = models.TextField()
    success_kpi = models.CharField(max_length=300, blank=True)
    vcam_stage = models.PositiveSmallIntegerField(choices=STAGES)
    containment = models.BooleanField(default=False)
    containment_action = models.TextField(blank=True)
    requires_validated_cause = models.BooleanField(default=False)
    equipment_risk = models.BooleanField(default=False)
    market_linkage = models.BooleanField(default=False)
    status = models.CharField(max_length=12, default="provisional")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["methodology", "code"], name="uniq_action_template")]


class Intervention(models.Model):
    class Kind(models.TextChoices):
        CONTAINMENT = "containment", "Critical-risk containment"
        INVESTIGATE = "investigate", "Investigate (evidence insufficient)"
        CAUSE = "cause", "Validated cause-specific action"
        MATURITY = "maturity", "Maturity-based candidate"
        MANUAL = "manual", "Consultant-added"

    class State(models.TextChoices):
        PROPOSED = "proposed", "Proposed"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        DONE = "done", "Done"

    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="interventions")
    finding = models.ForeignKey(Finding, null=True, blank=True, on_delete=models.SET_NULL, related_name="interventions")
    template = models.ForeignKey(ActionTemplate, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    cause = models.ForeignKey(RootCause, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    kind = models.CharField(max_length=12, choices=Kind.choices)
    indicator_code = models.CharField(max_length=10, blank=True)
    action = models.TextField()
    rationale = models.TextField(blank=True)
    alternatives = models.TextField(blank=True)
    # Every intervention needs a VCAM stage tag; NOT NULL on purpose (spec 8.1).
    vcam_stage = models.PositiveSmallIntegerField(choices=STAGES, validators=[MinValueValidator(2), MaxValueValidator(5)])
    vcam_reason = models.TextField(blank=True)  # required when the consultant changes the default stage
    ips_strategic = models.PositiveSmallIntegerField(null=True, blank=True)
    ips_stakeholder = models.PositiveSmallIntegerField(null=True, blank=True)
    ips_urgency = models.PositiveSmallIntegerField(null=True, blank=True)
    ips_feasibility = models.PositiveSmallIntegerField(null=True, blank=True)
    ips_dependency = models.PositiveSmallIntegerField(null=True, blank=True)
    ips_risk = models.PositiveSmallIntegerField(null=True, blank=True)
    ips_value = models.PositiveSmallIntegerField(null=True, blank=True)
    ips_score = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    priority = models.CharField(max_length=2, blank=True)
    override_p1 = models.BooleanField(default=False)
    containment_action = models.TextField(blank=True)
    owner = models.CharField(max_length=200, blank=True)
    start_date = models.DateField(null=True, blank=True)  # roadmap window opens; due_date closes it
    due_date = models.DateField(null=True, blank=True)
    kpi = models.CharField(max_length=300, blank=True)
    validation_method = models.CharField(max_length=300, blank=True)
    cost_range = models.CharField(max_length=100, blank=True)
    # The support envelope: what this action is budgeted at, which line of the envelope it sits under, and what must be
    # shown before the money is released. A budget is a proposal for the funder to approve, never a grant.
    cost_zar = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    funding_line = models.CharField(max_length=80, blank=True)
    release_condition = models.CharField(max_length=300, blank=True)
    benefit = models.TextField(blank=True)
    equipment_risk = models.BooleanField(default=False)
    market_linkage = models.BooleanField(default=False)
    depends_on = models.ManyToManyField("self", symmetrical=False, blank=True, related_name="dependents")
    status = models.CharField(max_length=10, choices=State.choices, default=State.PROPOSED)
    decision_reason = models.TextField(blank=True)
    decided_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)


class AuthoredRisk(models.Model):
    """A risk the assessment team records by hand (a legal exposure, a missing forum, a data-protection breach): not every
    risk shows up as a low maturity score. Rated like the indicator risks: likelihood x impact, each 1-5."""

    class State(models.TextChoices):
        OPEN = "open", "Open"
        MITIGATING = "mitigating", "Being mitigated"
        CLOSED = "closed", "Closed"

    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="authored_risks")
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    indicator_code = models.CharField(max_length=10, blank=True)
    likelihood = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    impact = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    mitigation = models.TextField(blank=True)
    containment = models.TextField(blank=True)  # what to do immediately, before the full mitigation
    owner = models.CharField(max_length=200, blank=True)
    due_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=State.choices, default=State.OPEN)
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class EvidenceRequest(models.Model):
    """A document or record still needed, who must supply it, by when, and which indicators it would settle."""

    class State(models.TextChoices):
        OPEN = "open", "Outstanding"
        RECEIVED = "received", "Received"
        WAIVED = "waived", "Not needed"

    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="evidence_requests")
    description = models.CharField(max_length=300)
    indicator_codes = models.JSONField(default=list, blank=True)
    requested_from = models.CharField(max_length=200, blank=True)
    due_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=State.choices, default=State.OPEN)
    note = models.TextField(blank=True)
    evidence = models.ForeignKey(Evidence, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["status", "due_date", "id"]


class KPIObservation(models.Model):
    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="kpis")
    kpi = models.CharField(max_length=40)
    period = models.DateField()
    unit = models.CharField(max_length=20, blank=True)
    direction = models.CharField(max_length=10, blank=True)  # higher | lower | zero
    baseline = models.DecimalField(max_digits=16, decimal_places=4, null=True, blank=True)
    target = models.DecimalField(max_digits=16, decimal_places=4, null=True, blank=True)
    actual = models.DecimalField(max_digits=16, decimal_places=4, null=True, blank=True)
    source = models.CharField(max_length=200, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["engagement", "kpi", "period"], name="uniq_kpi_period")]
        ordering = ["kpi", "period"]


class MaterialFlow(models.Model):
    """Monthly tonnes by material (spec MaterialFlowObservation). Missing periods stay missing."""

    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="flows")
    site = models.CharField(max_length=200, blank=True)
    period = models.DateField()
    material = models.CharField(max_length=60)
    stock_open = models.DecimalField(max_digits=12, decimal_places=3, default=0)
    tonnes_in = models.DecimalField(max_digits=12, decimal_places=3, default=0)
    tonnes_out = models.DecimalField(max_digits=12, decimal_places=3, default=0)  # sold / dispatched
    residue = models.DecimalField(max_digits=12, decimal_places=3, default=0)
    other_out = models.DecimalField(max_digits=12, decimal_places=3, default=0)
    rejected = models.DecimalField(max_digits=12, decimal_places=3, default=0)
    stock_close = models.DecimalField(max_digits=12, decimal_places=3, default=0)
    sales_zar = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    source_document = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["period", "material"]


class Beneficiary(TenantModel):
    """Enrolled owner, prospective owner, worker or co-op member (spec Beneficiary, BP-1). Protected data."""

    class Role(models.TextChoices):
        OWNER = "owner", "Owner / manager"
        PROSPECTIVE = "prospective_owner", "Prospective owner"
        WORKER = "worker", "Worker"
        MEMBER = "member", "Co-op member"
        PICKER = "waste_picker", "Waste picker"

    reference = models.CharField(max_length=30, unique=True)  # P-YY-NNNNNN-C
    engagement = models.ForeignKey(Engagement, null=True, blank=True, on_delete=models.SET_NULL, related_name="beneficiaries")
    enterprise_ref = models.CharField(max_length=30, blank=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.WORKER)
    full_name = models.CharField(max_length=200, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    id_number = models.CharField(max_length=20, blank=True)
    consent = models.JSONField(default=dict, blank=True)  # given, at, language, special_info
    profile = models.JSONField(default=dict, blank=True)  # BP-1 and A-part answers (protected)
    enrolled_on = models.DateField(null=True, blank=True)
    exit_on = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.reference


class CompetencyAssessment(models.Model):
    beneficiary = models.ForeignKey(Beneficiary, on_delete=models.CASCADE, related_name="competencies")
    framework = models.CharField(max_length=60)  # role framework, e.g. baler_operator
    framework_version = models.CharField(max_length=10, default="1")
    scores = models.JSONField(default=dict)  # element -> 0-5
    method = models.CharField(max_length=40, blank=True)  # observation / practical task / certificate
    assessor = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    assessed_on = models.DateField(auto_now_add=True)


class DevelopmentPlan(models.Model):
    class Kind(models.TextChoices):
        EDP = "EDP", "Enterprise Development Plan"
        IDP = "IDP", "Individual Development Plan"

    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="plans")
    kind = models.CharField(max_length=3, choices=Kind.choices)
    owner = models.ForeignKey(Beneficiary, null=True, blank=True, on_delete=models.CASCADE, related_name="plans")
    version = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=10, default="draft")  # draft | approved | superseded
    baseline_snapshot = models.ForeignKey(Snapshot, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    approved_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)


class PlanAction(models.Model):
    plan = models.ForeignKey(DevelopmentPlan, on_delete=models.CASCADE, related_name="actions")
    intervention = models.ForeignKey(Intervention, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    title = models.CharField(max_length=300)
    vcam_stage = models.PositiveSmallIntegerField(choices=STAGES)
    horizon = models.CharField(max_length=10, blank=True)  # 30 | 60 | 90 | long
    mentor = models.CharField(max_length=200, blank=True)
    owner = models.CharField(max_length=200, blank=True)
    target_date = models.DateField(null=True, blank=True)
    milestone = models.CharField(max_length=200, blank=True)
    cost = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    benefit = models.TextField(blank=True)
    actual = models.TextField(blank=True)
    status = models.CharField(max_length=12, default="planned")  # planned | in_progress | done | blocked
    completion_evidence = models.TextField(blank=True)


class LockedBaseline(models.Model):
    """Stage 1 baseline (KPI baselines, BP-5 earnings, EHI, FRI): written once, never edited."""

    engagement = models.OneToOneField(Engagement, on_delete=models.PROTECT, related_name="baseline")
    data = models.JSONField()
    locked_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    locked_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("The Stage 1 baseline is locked")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("The Stage 1 baseline is locked")


class Reassessment(models.Model):
    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="reassessments")
    due_on = models.DateField()
    label = models.CharField(max_length=30)
    done = models.BooleanField(default=False)


class FundingHandoff(models.Model):
    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="handoffs")
    idempotency_key = models.CharField(max_length=80, unique=True)
    payload = models.JSONField()
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)


class ImportBatch(models.Model):
    """Staged import (spec 11.2): validate, preview, then commit once per idempotency key."""

    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="imports")
    idempotency_key = models.CharField(max_length=80, unique=True)
    kind = models.CharField(max_length=20)  # material_flow | kpi | evidence
    source = models.CharField(max_length=60, default="manual")  # manual fallback or an Elanora module name
    payload = models.JSONField()
    errors = models.JSONField(default=list)
    status = models.CharField(max_length=10, default="staged")  # staged | committed | rejected
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)


class ProgrammeSite(models.Model):
    """One host site of a programme: where it is, what authorisations it holds, whether it is trading, and what blocks it.
    Which authorisations and barriers exist is set per methodology version (delivery.siteconfig)."""

    AUTH = (("not_started", "Not started"), ("applied", "Applied"), ("granted", "Granted"), ("not_required", "Not required"),
            ("unknown", "Not documented"), ("refused", "Refused"), ("expired", "Expired"))
    ACTIVITY = (("planned", "Planned"), ("equipped", "Equipped"), ("trading", "Trading"), ("paused", "Paused"), ("closed", "Closed"))

    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="programme_sites")
    name = models.CharField(max_length=200)
    district = models.CharField(max_length=120, blank=True)
    municipality = models.CharField(max_length=120, blank=True)
    host_site = models.CharField(max_length=200, blank=True)
    # The enterprise assessment of the business that runs this site, if it has been assessed on its own.
    enterprise = models.ForeignKey(Engagement, null=True, blank=True, on_delete=models.SET_NULL, related_name="programme_links")
    authorisations = models.JSONField(default=dict, blank=True)  # {code: {"status": ..., "ref": ...}}
    activity = models.CharField(max_length=10, choices=ACTIVITY, default="planned")
    barriers = models.JSONField(default=list, blank=True)
    gating_issue = models.TextField(blank=True)       # what is stopping the next step, from the latest evidence
    primary_blocker = models.CharField(max_length=24, blank=True)  # one of the programme's barrier codes
    sequence = models.JSONField(default=list, blank=True)  # this site's own order of authorisations (codes)
    lat = models.FloatField(null=True, blank=True)
    lon = models.FloatField(null=True, blank=True)
    geocode_grade = models.CharField(max_length=1, blank=True)  # A street address, B village or suburb, C nearest town (about 10 km)
    distance_to_buyer_km = models.PositiveIntegerField(null=True, blank=True)
    inspected = models.BooleanField(default=False)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["district", "name"]


class GovernanceItem(models.Model):
    """The governance pack: what the programme design promised against what the evidence shows, the decisions the client
    must take, and the rhythm of oversight. One register, four kinds, so a pack reads as one document."""

    KINDS = (("deliverable", "Planned deliverable"), ("design_risk", "Design risk against evidence"),
             ("decision", "Decision for the client"), ("cadence", "Governance cadence"),
             ("stakeholder", "Stakeholder and responsibilities"))
    ROLES = (("R", "Responsible: does the work"), ("A", "Accountable: answers for it"), ("C", "Consulted"), ("I", "Informed"))
    STATUSES = {
        "deliverable": (("not_evidenced", "Not evidenced"), ("draft", "Draft"), ("partly", "Partly delivered"), ("delivered", "Delivered")),
        "design_risk": (("not_in_place", "Not in place"), ("partly", "Partly in place"), ("in_place", "In place"),
                        ("unverified", "Unverified"), ("warning", "Warning sign"), ("materialised", "Materialised")),
        "decision": (("pending", "Awaiting decision"), ("approved", "Approved"), ("amended", "Approved with amendment"), ("deferred", "Deferred")),
        "cadence": (("not_started", "Not started"), ("active", "Active")),
        "stakeholder": (("not_engaged", "Not yet engaged"), ("engaged", "Engaged"), ("committed", "Committed in writing"), ("withdrawn", "Disengaged")),
    }

    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="governance_items")
    kind = models.CharField(max_length=12, choices=KINDS)
    title = models.CharField(max_length=300)
    detail = models.TextField(blank=True)        # mitigation promised / activity / what the decision commits
    evidence_note = models.TextField(blank=True)  # what the evidence shows
    reference = models.CharField(max_length=80, blank=True)  # planned rating, linked indicators or gates, frequency
    owner = models.CharField(max_length=200, blank=True)     # forum or person
    status = models.CharField(max_length=14)
    due_date = models.DateField(null=True, blank=True)
    decided_on = models.DateField(null=True, blank=True)
    responsibilities = models.JSONField(default=list, blank=True)  # stakeholder: [{"action": text, "role": R|A|C|I, "intervention": id or null}]
    order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["kind", "order", "id"]


class Checkpoint(models.Model):
    """A dated point on the roadmap (a stage gate, a review, a decision milestone). The trajectory shows the projected
    index at each: the approved interventions due on or before it, each reaching its target level."""

    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="checkpoints")
    title = models.CharField(max_length=200)
    date = models.DateField()
    note = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["date", "id"]


class RoadmapMeasure(models.Model):
    """A measure with its starting position and its proposed value at each checkpoint (free text, so it can be
    '12 of 22', 'monthly' or 'costed plan'). `targets` maps a checkpoint id to its text."""

    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="roadmap_measures")
    name = models.CharField(max_length=200)
    baseline = models.CharField(max_length=200, blank=True)
    targets = models.JSONField(default=dict, blank=True)
    order = models.PositiveIntegerField(default=0)
    # What sort of measure this is: an ordinary target by checkpoint, a condition that must hold before an enterprise
    # graduates from support, or one stage of an activation funnel with a count against a goal.
    KINDS = (("measure", "Target by checkpoint"), ("graduation", "Graduation criterion"), ("funnel", "Activation stage"))
    kind = models.CharField(max_length=12, choices=KINDS, default="measure")
    criterion = models.CharField(max_length=300, blank=True)  # graduation: what must be true, in the assessors' words
    met = models.BooleanField(default=False)
    met_on = models.DateField(null=True, blank=True)
    count = models.PositiveIntegerField(null=True, blank=True)  # activation stage: how many now
    goal = models.PositiveIntegerField(null=True, blank=True)   # activation stage: how many wanted
    nested = models.BooleanField(default=False)  # activation stage: counted out of the stage before it

    class Meta:
        ordering = ["order", "id"]


class SiteEvent(models.Model):
    """A dated reading of one site's compliance position, written whenever the tracked fields change or an update is
    logged. Movement and 'stuck' cases come from comparing these over time, never from overwriting history."""

    site = models.ForeignKey(ProgrammeSite, on_delete=models.CASCADE, related_name="events")
    on = models.DateField()
    note = models.TextField(blank=True)
    snapshot = models.JSONField(default=dict)  # {"authorisations": {code: status}, "blocker": code, "activity": str, "gating": str}
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["on", "id"]


class SpendLine(models.Model):
    """One line of programme or enterprise money: what was budgeted, spent, committed or left uncommitted, in the original
    currency and in rand. Unit costs divide these by counts the assessor records (and by the site register)."""

    class Phase(models.TextChoices):
        BUDGET = "budget", "Approved budget"
        SPENT = "spent", "Spent"
        COMMITTED = "committed", "Committed, not yet spent"
        UNCOMMITTED = "uncommitted", "Uncommitted"

    CURRENCIES = (("ZAR", "Rand"), ("USD", "US dollar"), ("EUR", "Euro"), ("GBP", "Pound"))

    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="spend_lines")
    phase = models.CharField(max_length=12, choices=Phase.choices)
    category = models.CharField(max_length=80, blank=True)  # e.g. Activity, Indirect, M&E, Contingency
    description = models.CharField(max_length=300)
    currency = models.CharField(max_length=3, choices=CURRENCIES, default="ZAR")
    amount_original = models.DecimalField(max_digits=16, decimal_places=2)
    fx_rate = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)  # rand per unit of currency
    amount_zar = models.DecimalField(max_digits=16, decimal_places=2)
    source = models.CharField(max_length=300, blank=True)  # the document or record it comes from
    verified = models.BooleanField(default=False)          # backed by disbursement or bank records seen by the assessors
    assumed = models.BooleanField(default=False)           # an estimated or assumed split rather than a recorded amount
    note = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["phase", "category", "id"]


class UnitBasis(models.Model):
    """A count that costs are divided by (enterprises, jobs, operating sites ...), with where the count comes from."""

    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="unit_bases")
    name = models.CharField(max_length=120)
    count = models.PositiveIntegerField()
    source = models.CharField(max_length=300, blank=True)
    note = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["id"]


class Buyer(models.Model):
    """Somewhere the programme's material could be sold or sent: a specialist buyer, scrap buy-back centre, aggregator, recycler or PRO."""

    KINDS = (("specialist", "Specialist buyer"), ("buy_back", "Scrap or buy-back centre"), ("aggregator", "Aggregator or hub"),
             ("recycler", "Recycler"), ("pro", "Producer responsibility organisation"), ("other", "Other"))

    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="buyers")
    name = models.CharField(max_length=200)
    kind = models.CharField(max_length=12, choices=KINDS, default="specialist")
    district = models.CharField(max_length=120, blank=True)
    location = models.CharField(max_length=300, blank=True)
    lat = models.FloatField(null=True, blank=True)
    lon = models.FloatField(null=True, blank=True)
    price_per_kg = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    source = models.CharField(max_length=300, blank=True)  # where the buyer was found, and when
    note = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["district", "name"]


class SupplyArea(models.Model):
    """Material generated in an area (a municipality, ward or district), as an estimate with its basis."""

    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="supply_areas")
    name = models.CharField(max_length=200)  # matched to a site's municipality, ignoring case
    district = models.CharField(max_length=120, blank=True)
    tonnes_per_year = models.DecimalField(max_digits=12, decimal_places=2)
    basis = models.CharField(max_length=300, blank=True)
    # Who lives there, entered with where the figures came from. All optional.
    population = models.PositiveIntegerField(null=True, blank=True)
    households = models.PositiveIntegerField(null=True, blank=True)
    poverty_pct = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    context_source = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["district", "name"]


class MarketModel(models.Model):
    """Assumptions behind the distance and sustainability tests. All optional: a test needing a missing one is not run."""

    engagement = models.OneToOneField(Engagement, on_delete=models.CASCADE, related_name="market_model")
    road_factor = models.DecimalField(max_digits=4, decimal_places=2, default=1.3)  # road distance = straight line x this
    near_km = models.PositiveIntegerField(default=30)
    far_km = models.PositiveIntegerField(default=100)
    capture_pct = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)  # share of generated material a site can collect
    price_per_kg = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    target_income_monthly = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    operating_cost_monthly = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    price_source = models.CharField(max_length=300, blank=True)
    # Hub economics: what a trip costs, what the material costs to buy, and which scenarios to show. Blank means not entered.
    cost_per_km = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    trips_per_month = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    purchase_price_per_kg = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    target_volume_kg_monthly = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    capture_scenarios = models.JSONField(default=list, blank=True)  # percentages; blank = 1, 2.5 and 5
    price_points = models.JSONField(default=list, blank=True)       # rand per kg to test; blank = the price above
    load_sizes = models.JSONField(default=list, blank=True)         # kg per trip; blank = 250, 500, 1000 and 1500
    note = models.TextField(blank=True)


class QualSource(models.Model):
    """One body of narrative evidence: a set of interviews, a monitoring report, a site-visit round, a survey, a document."""

    KINDS = (("interviews", "Interviews"), ("report", "Report"), ("site_visit", "Site visits"), ("survey", "Survey"),
             ("document", "Document"), ("other", "Other"))

    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="qual_sources")
    name = models.CharField(max_length=200)
    kind = models.CharField(max_length=12, choices=KINDS, default="report")
    dated = models.CharField(max_length=40, blank=True)  # free text: "Mar 2026", "Apr to Jul 2026"
    entries = models.PositiveIntegerField(null=True, blank=True)  # interviews held, site entries, responses ...
    note = models.CharField(max_length=300, blank=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]


class QualTheme(models.Model):
    """A theme that emerged from the material. `sources` lists the ids of the QualSources that carry it."""

    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="qual_themes")
    code = models.CharField(max_length=6)  # T1, T2 ...
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    sources = models.JSONField(default=list, blank=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]


class QualQuote(models.Model):
    """A short quotation supporting a theme, attributed by role only; never a name or contact detail."""

    theme = models.ForeignKey(QualTheme, on_delete=models.CASCADE, related_name="quotes")
    source = models.ForeignKey(QualSource, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    text = models.CharField(max_length=400)
    attributed_to = models.CharField(max_length=120, blank=True)  # a role: "Municipal official", "Beneficiary, district X"

    class Meta:
        ordering = ["id"]


class Triangulation(models.Model):
    """A quantitative finding tested against the themes: do they confirm it, explain it, qualify it, or contradict it?"""

    VERDICTS = (("confirms", "Confirms"), ("explains", "Explains"), ("qualifies", "Qualifies"), ("contradicts", "Contradicts"))

    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="triangulations")
    finding = models.CharField(max_length=400)
    themes = models.JSONField(default=list, blank=True)  # QualTheme ids
    indicator_codes = models.JSONField(default=list, blank=True)
    verdict = models.CharField(max_length=12, choices=VERDICTS)
    adds = models.TextField(blank=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]


class Contradiction(models.Model):
    """What was said against what the field record shows, and how the assessors read the gap."""

    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE, related_name="contradictions")
    topic = models.CharField(max_length=200)
    said = models.TextField()
    said_source = models.CharField(max_length=200, blank=True)
    record = models.TextField()
    record_source = models.CharField(max_length=200, blank=True)
    reading = models.TextField(blank=True)
    resolved = models.BooleanField(default=False)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]


class QualSettings(models.Model):
    engagement = models.OneToOneField(Engagement, on_delete=models.CASCADE, related_name="qual_settings")
    robust_share = models.DecimalField(max_digits=4, decimal_places=2, default=0.7)  # share of sources that must carry a theme
