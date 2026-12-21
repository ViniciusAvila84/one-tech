from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Max, Q
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render

from ..audit import record_system_log
from ..forms.statuses import StatusFilterForm, StatusForm
from ..models import Status
from .permissions import _has_global_access


@login_required
def status_list(request):
    if not _has_global_access(request.user):
        return HttpResponseForbidden()
    filter_form = StatusFilterForm(request.GET or None)
    statuses = Status.objects.all()
    filters_active = False

    if filter_form.is_valid():
        filters = filter_form.cleaned_data
        if filters["query"]:
            statuses = statuses.filter(
                Q(name__icontains=filters["query"])
                | Q(code__icontains=filters["query"])
            )
            filters_active = True
        if filters["created_from"]:
            statuses = statuses.filter(
                created_at__date__gte=filters["created_from"]
            )
            filters_active = True
        if filters["created_to"]:
            statuses = statuses.filter(created_at__date__lte=filters["created_to"])
            filters_active = True

    return render(
        request,
        "core/status_list.html",
        {
            "statuses": statuses,
            "filter_form": filter_form,
            "filters_active": filters_active,
        },
    )


@login_required
def status_create(request):
    if not _has_global_access(request.user):
        return HttpResponseForbidden()
    form = StatusForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        status = form.save(commit=False)
        current_max = Status.objects.aggregate(max_order=Max("sort_order"))[
            "max_order"
        ]
        status.sort_order = (current_max or 0) + 10
        status.save()
        record_system_log(
            request,
            f"Create status + {status.pk}",
            form.cleaned_data["user_log"],
        )
        messages.success(
            request,
            f'O status “{status.name}” foi criado com sucesso.',
        )
        return redirect("status_list")

    return render(
        request,
        "core/status_form.html",
        {"form": form},
    )


@login_required
def status_update(request, pk):
    if not _has_global_access(request.user):
        return HttpResponseForbidden()
    status = get_object_or_404(Status, pk=pk)
    form = StatusForm(
        request.POST if request.method == "POST" else None,
        instance=status,
    )
    if request.method == "POST" and form.is_valid():
        status = form.save()
        record_system_log(
            request,
            f"Edit status + {status.pk}",
            form.cleaned_data["user_log"],
        )
        messages.success(
            request,
            f'O nome do status foi atualizado para “{status.name}”.',
        )
        return redirect("status_list")

    return render(
        request,
        "core/status_form.html",
        {"form": form, "status": status, "is_editing": True},
    )
