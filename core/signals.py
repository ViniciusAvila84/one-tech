from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver

from .audit import record_system_log


@receiver(user_logged_in, dispatch_uid="core.audit.login")
def log_user_login(sender, request, user, **kwargs):
    record_system_log(request, "Login", actor_id=str(user.pk))


@receiver(user_logged_out, dispatch_uid="core.audit.logout")
def log_user_logout(sender, request, user, **kwargs):
    if user is not None:
        record_system_log(request, "Logout", actor_id=str(user.pk))


@receiver(user_login_failed, dispatch_uid="core.audit.login_failed")
def log_failed_login(sender, credentials, request, **kwargs):
    if request is not None:
        record_system_log(request, "Login failed", actor_id="System")
