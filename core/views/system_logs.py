import csv
from datetime import datetime, time, timedelta

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import (
    HttpResponseBadRequest,
    HttpResponseForbidden,
    StreamingHttpResponse,
)
from django.shortcuts import render
from django.utils import timezone

from ..forms.system_logs import SystemLogFilterForm
from ..models import SystemLog, User


class _CsvEcho:
    def write(self, value):
        return value


def _logs_for_user(user):
    logs = SystemLog.objects.select_related("office")
    if user.role in {User.Role.SUPER_ADMIN, User.Role.CONSULTANT}:
        return logs
    if user.role == User.Role.ADMIN and user.office_id:
        return logs.filter(office_id=user.office_id)
    return None


def _start_of_day(day):
    return timezone.make_aware(datetime.combine(day, time.min))


def _filtered_logs(logs, filter_form):
    filters_active = False
    if filter_form.is_valid():
        filters = filter_form.cleaned_data
        if filters["actor_id"]:
            logs = logs.filter(
                Q(actor_name__icontains=filters["actor_id"])
                | Q(actor_id__icontains=filters["actor_id"])
            )
            filters_active = True
        if filters["system_log"]:
            logs = logs.filter(system_log__icontains=filters["system_log"])
            filters_active = True
        if filters["user_log"]:
            logs = logs.filter(user_log__icontains=filters["user_log"])
            filters_active = True
        if filters["created_from"]:
            logs = logs.filter(
                created_at__gte=_start_of_day(filters["created_from"])
            )
            filters_active = True
        if filters["created_to"]:
            logs = logs.filter(
                created_at__lt=_start_of_day(
                    filters["created_to"] + timedelta(days=1)
                )
            )
            filters_active = True
    return logs.order_by("-id"), filters_active


@login_required
def system_log_list(request):
    logs = _logs_for_user(request.user)
    if logs is None:
        return HttpResponseForbidden()

    filter_form = SystemLogFilterForm(request.GET)
    logs, filters_active = _filtered_logs(logs, filter_form)
    page = Paginator(logs, 50).get_page(request.GET.get("page"))
    return render(
        request,
        "core/system_log_list.html",
        {
            "logs": page,
            "filter_form": filter_form,
            "filters_active": filters_active,
        },
    )


def _safe_csv_cell(value):
    if isinstance(value, str) and value.lstrip(" \t\r\n").startswith(
        ("=", "+", "-", "@")
    ):
        return "'" + value
    return value


@login_required
def system_log_export(request):
    logs = _logs_for_user(request.user)
    if logs is None:
        return HttpResponseForbidden()

    filter_form = SystemLogFilterForm(request.GET)
    if not filter_form.is_valid():
        return HttpResponseBadRequest("Os filtros informados são inválidos.")

    logs, _ = _filtered_logs(logs, filter_form)
    writer = csv.writer(_CsvEcho())

    def rows():
        yield "\ufeff"
        yield writer.writerow(
            [
                "ID do log",
                "Usuário",
                "Escritório",
                "Log do sistema",
                "Log do usuário",
                "Data e hora",
            ]
        )
        for log in logs.iterator(chunk_size=1000):
            values = [
                log.id,
                log.actor_name or "Usuário não identificado",
                log.office.name if log.office_id else "Plataforma",
                log.system_log,
                log.user_log,
                timezone.localtime(log.created_at).strftime("%Y-%m-%d %H:%M:%S"),
            ]
            yield writer.writerow(
                [_safe_csv_cell(value) for value in values]
            )

    response = StreamingHttpResponse(
        rows(),
        content_type="text/csv; charset=utf-8",
    )
    response["Content-Disposition"] = 'attachment; filename="onetech-logs.csv"'
    response["X-Content-Type-Options"] = "nosniff"
    return response
