from django.db import models

from .models import Organisation


class TenantQuerySet(models.QuerySet):
    def for_user(self, user):
        """Rows the user may see. Default deny."""
        org = getattr(user, "organisation", None)
        if not getattr(user, "is_authenticated", False) or org is None:
            return self.none()
        if org.kind == Organisation.Kind.CONSULTANCY:
            return self.filter(tenant=org)
        if org.kind == Organisation.Kind.CLIENT:
            return self.filter(tenant_id=org.parent_id, client=org)
        return self.none()  # ponytail: funder access is scoped per engagement in module M08


class TenantModel(models.Model):
    """Base for every business record: belongs to a consultancy tenant and, usually, a client."""

    tenant = models.ForeignKey(Organisation, on_delete=models.PROTECT, related_name="+")
    client = models.ForeignKey(
        Organisation, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )

    objects = TenantQuerySet.as_manager()

    class Meta:
        abstract = True
