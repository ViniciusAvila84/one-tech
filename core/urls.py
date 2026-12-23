from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from .forms.auth import ResetPasswordForm
from .views import (
    auth,
    companies,
    dashboard,
    files,
    offices,
    statuses,
    system_logs,
    teams,
    users,
)

urlpatterns = [
    path(
        "login/",
        auth.OneTechLoginView.as_view(
            template_name="core/login.html",
            redirect_authenticated_user=True,
        ),
        name="login",
    ),
    path(
        "recuperar-senha/",
        auth.password_recovery,
        name="password_recovery",
    ),
    path(
        "recuperar-senha/concluida/",
        auth.password_recovery_done,
        name="password_recovery_done",
    ),
    path(
        "redefinir-senha/concluida/",
        auth_views.PasswordResetCompleteView.as_view(
            template_name="core/password_reset_complete.html",
        ),
        name="password_reset_complete",
    ),
    path(
        "redefinir-senha/<uidb64>/<token>/",
        auth.AuditedPasswordResetConfirmView.as_view(
            template_name="core/password_reset_confirm.html",
            form_class=ResetPasswordForm,
            success_url=reverse_lazy("password_reset_complete"),
        ),
        name="password_reset_confirm",
    ),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("usuarios/", users.user_list, name="user_list"),
    path("usuarios/novo/", users.user_create, name="user_create"),
    path(
        "usuarios/<uuid:pk>/foto/",
        files.user_profile_photo,
        name="user_profile_photo",
    ),
    path(
        "usuarios/<uuid:pk>/editar/",
        users.user_update,
        name="user_update",
    ),
    path("empresas/", companies.company_list, name="company_list"),
    path("empresas/nova/", companies.company_create, name="company_create"),
    path("empresas/<uuid:pk>/", companies.company_detail, name="company_detail"),
    path("equipes/", teams.team_list, name="team_list"),
    path("equipes/nova/", teams.team_create, name="team_create"),
    path("equipes/<uuid:pk>/editar/", teams.team_update, name="team_update"),
    path(
        "empresas/<uuid:pk>/logo/",
        files.company_logo,
        name="company_logo",
    ),
    path(
        "empresas/<uuid:pk>/editar/",
        companies.company_update,
        name="company_update",
    ),
    path("escritorios/", offices.office_list, name="office_list"),
    path("escritorios/novo/", offices.office_create, name="office_create"),
    path(
        "escritorios/<uuid:pk>/logo/",
        files.office_logo,
        name="office_logo",
    ),
    path(
        "escritorios/<uuid:pk>/editar/",
        offices.office_update,
        name="office_update",
    ),
    path("configuracoes/status/", statuses.status_list, name="status_list"),
    path("configuracoes/status/novo/", statuses.status_create, name="status_create"),
    path(
        "configuracoes/status/<uuid:pk>/editar/",
        statuses.status_update,
        name="status_update",
    ),
    path(
        "configuracoes/log/exportar.csv",
        system_logs.system_log_export,
        name="system_log_export",
    ),
    path(
        "configuracoes/log/",
        system_logs.system_log_list,
        name="system_log_list",
    ),
    path(
        "primeiro-acesso/trocar-senha/",
        auth.first_login_password_change,
        name="first_login_password_change",
    ),
    path("perfil/", users.profile, name="profile"),
    path("", dashboard.home, name="home"),
]
