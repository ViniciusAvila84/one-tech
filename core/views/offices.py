from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render

from ..audit import record_system_log
from ..forms.offices import OfficeFilterForm, OfficeForm
from ..models import Office
from .permissions import _has_global_access


@login_required
def office_list(request):
    if not _has_global_access(request.user):
        return HttpResponseForbidden()

    filter_form = OfficeFilterForm(request.GET or None)
    offices = Office.objects.all()
    filters_active = False

    if filter_form.is_valid():
        filters = filter_form.cleaned_data
        if filters["name"]:
            offices = offices.filter(name__icontains=filters["name"])
            filters_active = True
        if filters["city"]:
            offices = offices.filter(city=filters["city"])
            filters_active = True
        if filters["state"]:
            offices = offices.filter(state=filters["state"])
            filters_active = True
        if filters["created_from"]:
            offices = offices.filter(
                created_at__date__gte=filters["created_from"]
            )
            filters_active = True
        if filters["created_to"]:
            offices = offices.filter(created_at__date__lte=filters["created_to"])
            filters_active = True
        ordering = filters["ordering"] or "name"
    else:
        ordering = "name"

    offices = offices.select_related("status").order_by(ordering, "name", "id")
    return render(
        request,
        "core/office_list.html",
        {
            "offices": offices,
            "filter_form": filter_form,
            "filters_active": filters_active,
        },
    )


@login_required
def office_create(request):
    if not _has_global_access(request.user):
        return HttpResponseForbidden()

    form = OfficeForm(
        request.POST if request.method == "POST" else None,
        request.FILES if request.method == "POST" else None,
    )
    if request.method == "POST" and form.is_valid():
        office = form.save()
        record_system_log(
            request,
            f"Create escritório + {office.pk}",
            form.cleaned_data["user_log"],
            office=office,
        )
        messages.success(
            request,
            f'O escritório “{office.name}” foi cadastrado com sucesso.',
        )
        return redirect("office_list")

    return render(request, "core/office_form.html", {"form": form})


@login_required
def office_update(request, pk):
    if not _has_global_access(request.user):
        return HttpResponseForbidden()

    office = get_object_or_404(Office, pk=pk)
    form = OfficeForm(
        request.POST if request.method == "POST" else None,
        request.FILES if request.method == "POST" else None,
        instance=office,
    )
    if request.method == "POST" and form.is_valid():
        previous_logo = office.logo.name
        office = form.save()
        record_system_log(
            request,
            f"Edit escritório + {office.pk}",
            form.cleaned_data["user_log"],
            office=office,
        )
        if previous_logo and previous_logo != office.logo.name:
            office.logo.storage.delete(previous_logo)
        messages.success(
            request,
            f'O escritório “{office.name}” foi atualizado com sucesso.',
        )
        return redirect("office_list")

    return render(
        request,
        "core/office_form.html",
        {"form": form, "office": office, "is_editing": True},
    )
