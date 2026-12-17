"""A test-only tenant model. It points at Organisation, so any test that deletes an organisation needs its table too."""
from django.db import models

from apps.core.tenancy import TenantModel


class Doc(TenantModel):
    title = models.CharField(max_length=20)

    class Meta:
        app_label = "core"
