from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .audit import record_system_log
from .models import Status, SystemLog, User


@admin.register(User)
class OneTechUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        (
            "Acesso One Tech",
            {"fields": ("role", "status", "company", "must_change_password")},
        ),
    )
    readonly_fields = ("must_change_password",)
    list_display = (
        "username",
        "first_name",
        "last_name",
        "company",
        "role",
        "status",
        "must_change_password",
        "is_active",
    )
    list_filter = (
        "company",
        "role",
        "status",
        "must_change_password",
        "is_active",
        "is_staff",
    )

    def has_add_permission(self, request):
        return False

    def save_model(self, request, obj, form, change):
        if obj.role != User.Role.SUPER_ADMIN:
            obj.is_staff = False
            obj.is_superuser = False
        super().save_model(request, obj, form, change)
        action = "Edit user" if change else "Create user"
        record_system_log(request, f"{action} + {obj.pk}", company=obj.company)


@admin.register(Status)
class StatusAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "created_at", "sort_order")
    search_fields = ("code", "name", "description")
    ordering = ("sort_order", "name")

    def get_readonly_fields(self, request, obj=None):
        if obj:
            return ("code", "created_at", "description", "sort_order")
        return ()

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        action = "Edit status" if change else "Create status"
        record_system_log(request, f"{action} + {obj.pk}")


@admin.register(SystemLog)
class SystemLogAdmin(admin.ModelAdmin):
    list_display = ("id", "actor_name", "company", "system_log", "created_at")
    list_filter = ("company",)
    search_fields = ("actor_name", "actor_id", "system_log", "user_log")
    ordering = ("-id",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
