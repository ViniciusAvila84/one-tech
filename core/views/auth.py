from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.urls import reverse

from ..audit import record_system_log
from ..forms.auth import FirstLoginPasswordForm, PasswordRecoveryRequestForm


class OneTechLoginView(auth_views.LoginView):
    def get_success_url(self):
        if (
            self.request.user.is_authenticated
            and self.request.user.must_change_password
        ):
            return reverse("first_login_password_change")
        return super().get_success_url()


@login_required
def first_login_password_change(request):
    user = request.user
    if not user.must_change_password:
        return redirect("home")

    form = FirstLoginPasswordForm(
        user,
        request.POST if request.method == "POST" else None,
    )
    if request.method == "POST" and form.is_valid():
        user = form.save()
        user.must_change_password = False
        user.save(update_fields={"password", "must_change_password"})
        update_session_auth_hash(request, user)
        record_system_log(
            request,
            f"First login password change + {user.pk}",
        )
        messages.success(request, "Senha atualizada. Bem-vindo ao OneTech.")
        return redirect("home")

    return render(
        request,
        "core/first_login_password_change.html",
        {"form": form},
    )


def password_recovery(request):
    form = PasswordRecoveryRequestForm(
        request.POST if request.method == "POST" else None
    )
    if request.method == "POST" and form.is_valid():
        record_system_log(request, "Password recovery requested")
        return redirect("password_recovery_done")

    return render(request, "core/password_recovery.html", {"form": form})


def password_recovery_done(request):
    return render(request, "core/password_recovery_done.html")


class AuditedPasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    def form_valid(self, form):
        response = super().form_valid(form)
        record_system_log(
            self.request,
            f"Reset password + {self.user.pk}",
            actor_id="System",
            company=self.user.company,
        )
        return response
