from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render

from ..audit import record_system_log
from ..forms.companies import CompanyFilterForm, CompanyForm
from ..models import Company
from .permissions import _is_super_admin


@login_required
def company_list(request):
    if not _is_super_admin(request.user):
        return HttpResponseForbidden()

    filter_form = CompanyFilterForm(request.GET or None)
    companies = Company.objects.all()
    filters_active = False

    if filter_form.is_valid():
        filters = filter_form.cleaned_data
        if filters["name"]:
            companies = companies.filter(name__icontains=filters["name"])
            filters_active = True
        if filters["city"]:
            companies = companies.filter(city=filters["city"])
            filters_active = True
        if filters["state"]:
            companies = companies.filter(state=filters["state"])
            filters_active = True
        if filters["created_from"]:
            companies = companies.filter(
                created_at__date__gte=filters["created_from"]
            )
            filters_active = True
        if filters["created_to"]:
            companies = companies.filter(created_at__date__lte=filters["created_to"])
            filters_active = True
        ordering = filters["ordering"] or "name"
    else:
        ordering = "name"

    companies = companies.select_related("status").order_by(ordering, "name", "id")
    return render(
        request,
        "core/company_list.html",
        {
            "companies": companies,
            "filter_form": filter_form,
            "filters_active": filters_active,
        },
    )


@login_required
def company_create(request):
    if not _is_super_admin(request.user):
        return HttpResponseForbidden()

    form = CompanyForm(
        request.POST if request.method == "POST" else None,
        request.FILES if request.method == "POST" else None,
    )
    if request.method == "POST" and form.is_valid():
        company = form.save()
        record_system_log(
            request,
            f"Create empresa + {company.pk}",
            form.cleaned_data["user_log"],
            company=company,
        )
        messages.success(
            request,
            f"A empresa “{company.name}” foi cadastrada com sucesso.",
        )
        return redirect("company_list")

    return render(request, "core/company_form.html", {"form": form})


@login_required
def company_update(request, pk):
    if not _is_super_admin(request.user):
        return HttpResponseForbidden()

    company = get_object_or_404(Company, pk=pk)
    form = CompanyForm(
        request.POST if request.method == "POST" else None,
        request.FILES if request.method == "POST" else None,
        instance=company,
    )
    if request.method == "POST" and form.is_valid():
        previous_logo = company.logo.name
        company = form.save()
        record_system_log(
            request,
            f"Edit empresa + {company.pk}",
            form.cleaned_data["user_log"],
            company=company,
        )
        if previous_logo and previous_logo != company.logo.name:
            company.logo.storage.delete(previous_logo)
        messages.success(
            request,
            f"A empresa “{company.name}” foi atualizada com sucesso.",
        )
        return redirect("company_list")

    return render(
        request,
        "core/company_form.html",
        {"form": form, "company": company, "is_editing": True},
    )
