"""Roster, user and policy management for administrators, using Django's admin site (W3.1)."""
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from app.persistence import models


@admin.register(models.User)
class OpenHoursUserAdmin(UserAdmin):
    list_display = ("username", "first_name", "last_name", "role", "is_active")
    list_filter = ("role", "is_active")
    fieldsets = UserAdmin.fieldsets + (("Open Hours", {"fields": ("role",)}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("Open Hours", {"fields": ("role", "first_name", "last_name", "email")}),)


class EnrollmentInline(admin.TabularInline):
    model = models.Enrollment
    extra = 1


@admin.register(models.Section)
class SectionAdmin(admin.ModelAdmin):
    list_display = ("__str__", "kind", "instructor", "weekly_booking_limit", "booking_window_days")
    inlines = [EnrollmentInline]


admin.site.register(models.Course)


@admin.register(models.Event)
class EventAdmin(admin.ModelAdmin):
    """Read-only: the event log is append-only for everyone, administrators included."""

    list_display = ("occurred_at", "type", "appointment_id", "slot_id", "rule_id", "actor_id")
    list_filter = ("type",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.site_header = "Open Hours administration"
admin.site.site_title = "Open Hours"
