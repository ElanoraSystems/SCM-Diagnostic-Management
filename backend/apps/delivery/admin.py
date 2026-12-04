from django.contrib import admin

from .models import ActionTemplate, Finding, Intervention, KPIObservation


@admin.register(ActionTemplate)
class ActionTemplateAdmin(admin.ModelAdmin):
    """SCM replaces the provisional seed (72 x 6 generic ladder plus Exhibit 18 rules) here; rules are versioned
    with the methodology, so approved assessments never change."""

    list_display = ("code", "indicator_code", "level_min", "level_max", "vcam_stage", "containment", "status")
    list_filter = ("methodology", "vcam_stage", "containment", "status")
    search_fields = ("code", "indicator_code", "action")


admin.site.register(Finding)
admin.site.register(Intervention)
admin.site.register(KPIObservation)
