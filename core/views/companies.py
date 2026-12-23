from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render

from ..audit import record_system_log
from ..forms.companies import CompanyFilterForm, CompanyForm
from ..access import visible_companies
from ..models import Company, User
from .permissions import _has_global_access


def _companies_for_user(user):
    if user.role not in {
        User.Role.SUPER_ADMIN,
        User.Role.CONSULTANT,
        User.Role.ADMIN,
        User.Role.MANAGER,
        User.Role.ANALYST,
    }:
        return None
    if user.role not in {User.Role.SUPER_ADMIN, User.Role.CONSULTANT} and not user.office_id:
        return None
    return visible_companies(user).annotate(
        team_count=Count("service_teams", distinct=True)
    )


@login_required
def company_list(request):
    companies = _companies_for_user(request.user)
    if companies is None:
        return HttpResponseForbidden()

    global_access = _has_global_access(request.user)
    filter_form = CompanyFilterForm(
        request.GET or None,
        companies=companies,
        restrict_office=not global_access,
    )
    filters_active = False

    if filter_form.is_valid():
        filters = filter_form.cleaned_data
        if filters["name"]:
            companies = companies.filter(name__icontains=filters["name"])
            filters_active = True
        if filters.get("office"):
            companies = companies.filter(office=filters["office"])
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

    companies = companies.order_by(ordering, "name", "id")
    return render(
        request,
        "core/company_list.html",
        {
            "companies": companies,
            "filter_form": filter_form,
            "filters_active": filters_active,
            "show_office": global_access,
            "can_manage": request.user.role in {
                User.Role.SUPER_ADMIN, User.Role.CONSULTANT, User.Role.ADMIN
            },
            "is_team_scoped": request.user.role in {
                User.Role.MANAGER, User.Role.ANALYST
            },
        },
    )


@login_required
def company_detail(request, pk):
    companies = _companies_for_user(request.user)
    if companies is None:
        return HttpResponseForbidden()
    company = get_object_or_404(companies, pk=pk)
    return render(request, "core/company_detail.html", {"company": company})


@login_required
def company_create(request):
    if request.user.role not in {
        User.Role.SUPER_ADMIN,
        User.Role.CONSULTANT,
        User.Role.ADMIN,
    }:
        return HttpResponseForbidden()

    fixed_office = None
    if request.user.role == User.Role.ADMIN:
        fixed_office = request.user.office
        if fixed_office is None:
            return HttpResponseForbidden()

    form = CompanyForm(
        request.POST if request.method == "POST" else None,
        request.FILES if request.method == "POST" else None,
        fixed_office=fixed_office,
    )
    if request.method == "POST" and form.is_valid():
        company = form.save()
        record_system_log(
            request,
            f"Create empresa cliente + {company.pk}",
            form.cleaned_data["user_log"],
            office=company.office,
        )
        messages.success(
            request,
            f'A empresa “{company.name}” foi cadastrada para '
            f'o escritório “{company.office.name}”.',
        )
        return redirect("company_list")

    return render(request, "core/company_form.html", {"form": form})


@login_required
def company_update(request, pk):
    if request.user.role not in {
        User.Role.SUPER_ADMIN,
        User.Role.CONSULTANT,
        User.Role.ADMIN,
    }:
        return HttpResponseForbidden()

    companies = _companies_for_user(request.user)
    if companies is None:
        return HttpResponseForbidden()
    company = get_object_or_404(companies, pk=pk)
    fixed_office = (
        request.user.office if request.user.role == User.Role.ADMIN else None
    )
    form = CompanyForm(
        request.POST if request.method == "POST" else None,
        request.FILES if request.method == "POST" else None,
        instance=company,
        fixed_office=fixed_office,
    )
    if request.method == "POST" and form.is_valid():
        previous_logo = company.logo.name
        company = form.save()
        record_system_log(
            request,
            f"Edit empresa cliente + {company.pk}",
            form.cleaned_data["user_log"],
            office=company.office,
        )
        if previous_logo and previous_logo != company.logo.name:
            company.logo.storage.delete(previous_logo)
        messages.success(
            request,
            f'A empresa “{company.name}” foi atualizada com sucesso.',
        )
        return redirect("company_list")

    return render(
        request,
        "core/company_form.html",
        {
            "form": form,
            "company": company,
            "is_editing": True,
            "show_office": _has_global_access(request.user),
        },
    )
