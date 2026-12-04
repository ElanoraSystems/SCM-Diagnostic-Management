from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import AuditLog, Organisation, User


@admin.register(User)
class SCMUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (("SCM", {"fields": ("organisation", "role")}),)
    list_display = ("username", "email", "organisation", "role", "is_active")


@admin.register(Organisation)
class OrganisationAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "parent")
    list_filter = ("kind",)


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("at", "user", "action", "model", "object_id")
    readonly_fields = [f.name for f in AuditLog._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
