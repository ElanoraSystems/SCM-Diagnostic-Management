from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models


class Organisation(models.Model):
    """The consultancy (tenant), its client companies and funders."""

    class Kind(models.TextChoices):
        CONSULTANCY = "consultancy", "Consultancy (tenant)"
        CLIENT = "client", "Client company"
        FUNDER = "funder", "Funder"

    name = models.CharField(max_length=200)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="children",
        help_text="The consultancy tenant a client or funder belongs to.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

    @property
    def tenant_id(self):
        return self.pk if self.kind == self.Kind.CONSULTANCY else self.parent_id


class User(AbstractUser):
    class Role(models.TextChoices):
        ASSESSOR = "assessor", "Assessor"
        REVIEWER = "reviewer", "Reviewer"
        ENGAGEMENT_LEAD = "engagement_lead", "Engagement lead"
        METHODOLOGY_ADMIN = "methodology_admin", "Methodology administrator"
        CLIENT_VIEWER = "client_viewer", "Client viewer"
        CLIENT_CONTRIBUTOR = "client_contributor", "Client contributor"
        FUNDER_VIEWER = "funder_viewer", "Funder viewer"

    organisation = models.ForeignKey(
        Organisation, null=True, blank=True, on_delete=models.PROTECT, related_name="users"
    )
    role = models.CharField(max_length=30, choices=Role.choices, blank=True)


class AuditLog(models.Model):
    """Append-only record of who did what (spec: audit logs, change history)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    action = models.CharField(max_length=50)
    model = models.CharField(max_length=100)
    object_id = models.CharField(max_length=64)
    changes = models.JSONField(default=dict, blank=True)
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-at", "-id"]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("Audit log entries are append-only")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Audit log entries cannot be deleted")

    @classmethod
    def record(cls, user, action, instance, changes=None):
        return cls.objects.create(
            user=user if getattr(user, "is_authenticated", False) else None,
            action=action,
            model=instance._meta.label,
            object_id=str(instance.pk),
            changes=changes or {},
        )


class RefCounter(models.Model):
    """Per-type, per-year sequence behind the system-generated reference numbers."""

    kind = models.CharField(max_length=2)
    year = models.PositiveSmallIntegerField()
    last = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["kind", "year"], name="uniq_ref_counter")]


class FileBlob(models.Model):
    """Content-addressed file bytes; the database backend for evidence storage."""

    sha256 = models.CharField(max_length=64, unique=True)
    size = models.BigIntegerField()
    content = models.BinaryField(editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
