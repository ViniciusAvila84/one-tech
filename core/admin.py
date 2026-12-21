from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .audit import record_system_log
from .models import Status, SystemLog, User


def _is_consultant(user):
    return user.role == User.Role.CONSULTANT


def _can_access_admin(user):
    return user.is_superuser or _is_consultant(user)


@admin.register(User)
class OneTechUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        (
            "Acesso Conecta",
            {"fields": ("role", "status", "office", "must_change_password")},
        ),
    )
    readonly_fields = ("must_change_password",)
    list_display = (
        "username",
        "first_name",
        "last_name",
        "office",
        "role",
        "status",
        "must_change_password",
        "is_active",
    )
    list_filter = (
        "office",
        "role",
        "status",
        "must_change_password",
        "is_active",
        "is_staff",
    )

    def has_add_permission(self, request):
        return False

    def has_module_permission(self, request):
        return _can_access_admin(request.user)

    def has_view_permission(self, request, obj=None):
        if _is_consultant(request.user):
            return obj is None or obj.role not in {
                User.Role.SUPER_ADMIN,
                User.Role.CONSULTANT,
            }
        return super().has_view_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        if _is_consultant(request.user):
            return obj is None or obj.role not in {
                User.Role.SUPER_ADMIN,
                User.Role.CONSULTANT,
            }
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if _is_consultant(request.user):
            return obj is None or obj.role not in {
                User.Role.SUPER_ADMIN,
                User.Role.CONSULTANT,
            }
        return super().has_delete_permission(request, obj)

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        if _is_consultant(request.user):
            queryset = queryset.exclude(
                role__in=(User.Role.SUPER_ADMIN, User.Role.CONSULTANT)
            )
        return queryset

    def get_form(self, request, obj=None, change=False, **kwargs):
        form = super().get_form(request, obj, change=change, **kwargs)
        if _is_consultant(request.user) and "role" in form.base_fields:
            form.base_fields["role"].choices = tuple(
                choice
                for choice in form.base_fields["role"].choices
                if choice[0] in {User.Role.ADMIN, User.Role.ANALYST}
            )
        return form

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        action = "Edit user" if change else "Create user"
        record_system_log(request, f"{action} + {obj.pk}", office=obj.office)

    def delete_model(self, request, obj):
        user_id = obj.pk
        office = obj.office
        super().delete_model(request, obj)
        record_system_log(request, f"Delete user + {user_id}", office=office)

    def delete_queryset(self, request, queryset):
        users = [(user.pk, user.office) for user in queryset]
        super().delete_queryset(request, queryset)
        for user_id, office in users:
            record_system_log(
                request,
                f"Delete user + {user_id}",
                office=office,
            )


@admin.register(Status)
class StatusAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "created_at", "sort_order")
    search_fields = ("code", "name", "description")
    ordering = ("sort_order", "name")

    def has_module_permission(self, request):
        return _can_access_admin(request.user)

    def has_view_permission(self, request, obj=None):
        return _can_access_admin(request.user)

    def has_add_permission(self, request):
        return _can_access_admin(request.user)

    def has_change_permission(self, request, obj=None):
        return _can_access_admin(request.user)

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
    list_display = ("id", "actor_name", "office", "system_log", "created_at")
    list_filter = ("office",)
    search_fields = ("actor_name", "actor_id", "system_log", "user_log")
    ordering = ("-id",)

    def has_module_permission(self, request):
        return _can_access_admin(request.user)

    def has_view_permission(self, request, obj=None):
        return _can_access_admin(request.user)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
