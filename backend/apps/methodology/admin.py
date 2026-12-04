from django.contrib import admin

from . import models


@admin.register(models.MethodologyVersion)
class MethodologyVersionAdmin(admin.ModelAdmin):
    list_display = ("code", "status", "effective_from")


@admin.register(models.Indicator)
class IndicatorAdmin(admin.ModelAdmin):
    list_display = ("code", "title", "weight", "critical", "rapid_screen", "fri_member", "status")
    list_filter = ("version", "domain", "dimension", "critical", "rapid_screen", "fri_member", "status")
    search_fields = ("code", "title")


@admin.register(models.LegalRegisterEntry)
class LegalRegisterEntryAdmin(admin.ModelAdmin):
    list_display = ("instrument", "status", "review_status")
    list_filter = ("version", "review_status")


for model in (
    models.Dimension,
    models.Domain,
    models.ClassificationBand,
    models.Gate,
    models.SizeThreshold,
    models.Segment,
):
    admin.site.register(model)
