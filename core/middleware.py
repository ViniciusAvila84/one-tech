from urllib.parse import urlsplit

from django.conf import settings
from django.db import transaction
from django.shortcuts import redirect
from django.utils.deprecation import MiddlewareMixin

from .audit import record_system_log


class SystemAuditMiddleware:
    MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method not in self.MUTATING_METHODS:
            return self.get_response(request)

        with transaction.atomic():
            response = self.get_response(request)
            if response.status_code >= 400:
                transaction.set_rollback(True)
            elif not (
                getattr(request, "_system_log_recorded", False)
                or getattr(request, "_skip_system_audit", False)
            ):
                match = getattr(request, "resolver_match", None)
                action = match.view_name if match else request.method
                record_system_log(
                    request,
                    f"Ação concluída: {request.method} {action}",
                )
            return response


class FirstLoginPasswordChangeMiddleware(MiddlewareMixin):
    ALLOWED_URL_NAMES = {"first_login_password_change", "logout"}

    def process_view(self, request, view_func, view_args, view_kwargs):
        user = request.user
        if not user.is_authenticated or not user.must_change_password:
            return None

        if request.resolver_match.url_name in self.ALLOWED_URL_NAMES:
            return None

        static_prefix = "/" + urlsplit(settings.STATIC_URL).path.lstrip("/")
        if static_prefix != "/" and request.path_info.startswith(static_prefix):
            return None

        request._skip_system_audit = True
        return redirect("first_login_password_change")
