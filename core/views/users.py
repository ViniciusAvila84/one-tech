from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render

from ..audit import record_system_log
from ..forms.users import (
    ProfileForm,
    UserCreateForm,
    UserFilterForm,
    UserPasswordChangeForm,
    UserUpdateForm,
)
from ..models import User


@login_required
def profile(request):
    user = request.user
    can_demote_role = user.role == User.Role.ADMIN
    profile_form = ProfileForm(instance=user)
    password_form = UserPasswordChangeForm(user)

    if request.method == "POST":
        if request.POST.get("form_type") == "password":
            password_form = UserPasswordChangeForm(user, request.POST)
            if password_form.is_valid():
                user = password_form.save()
                record_system_log(
                    request,
                    f"Change password + {user.pk}",
                    password_form.cleaned_data["user_log"],
                )
                update_session_auth_hash(request, user)
                messages.success(request, "Senha atualizada com sucesso.")
                return redirect("profile")
        else:
            profile_form = ProfileForm(
                request.POST,
                request.FILES,
                instance=user,
            )
            if profile_form.is_valid():
                previous_photo = user.profile_photo.name
                user = profile_form.save()
                record_system_log(
                    request,
                    f"Edit user profile + {user.pk}",
                    profile_form.cleaned_data["user_log"],
                )
                if previous_photo and previous_photo != user.profile_photo.name:
                    user.profile_photo.storage.delete(previous_photo)
                messages.success(request, "Perfil atualizado com sucesso.")
                return redirect("profile")

    return render(
        request,
        "core/profile.html",
        {
            "profile_form": profile_form,
            "password_form": password_form,
            "can_demote_role": can_demote_role,
        },
    )


@login_required
def user_list(request):
    if request.user.role not in {
        User.Role.SUPER_ADMIN,
        User.Role.CONSULTANT,
        User.Role.ADMIN,
    }:
        return HttpResponseForbidden()

    office_restricted = request.user.role == User.Role.ADMIN
    if office_restricted and not request.user.office_id:
        return HttpResponseForbidden()

    filter_form = UserFilterForm(
        request.GET or None,
        restrict_office=office_restricted,
        allow_consultants=request.user.role == User.Role.SUPER_ADMIN,
    )
    users = User.objects.exclude(role=User.Role.SUPER_ADMIN)
    if request.user.role == User.Role.CONSULTANT:
        users = users.exclude(role=User.Role.CONSULTANT)
    users = users.select_related("office", "company", "status")
    if office_restricted:
        users = users.filter(office_id=request.user.office_id)
    filters_active = False

    if filter_form.is_valid():
        filters = filter_form.cleaned_data
        if filters["query"]:
            users = users.filter(
                Q(username__icontains=filters["query"])
                | Q(first_name__icontains=filters["query"])
                | Q(last_name__icontains=filters["query"])
                | Q(email__icontains=filters["query"])
            )
            filters_active = True
        if filters.get("office"):
            users = users.filter(office=filters["office"])
            filters_active = True
        if filters["role"]:
            users = users.filter(role=filters["role"])
            filters_active = True

    page = Paginator(users.order_by("first_name", "last_name", "username", "id"), 25)
    return render(
        request,
        "core/user_list.html",
        {
            "users": page.get_page(request.GET.get("page")),
            "filter_form": filter_form,
            "filters_active": filters_active,
        },
    )


@login_required
def user_create(request):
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

    form = UserCreateForm(
        request.POST if request.method == "POST" else None,
        request.FILES if request.method == "POST" else None,
        fixed_office=fixed_office,
        can_manage_consultants=request.user.role == User.Role.SUPER_ADMIN,
    )
    if request.method == "POST" and form.is_valid():
        user = form.save()
        record_system_log(
            request,
            f"Create user + {user.pk}",
            form.cleaned_data["user_log"],
            office=user.office,
        )
        if user.role == User.Role.CONTACT:
            messages.success(
                request,
                f'O contato “{user.username}” foi cadastrado sem acesso à plataforma.',
            )
        else:
            messages.success(
                request,
                f'O usuário “{user.username}” foi cadastrado e deverá trocar '
                "a senha no primeiro acesso.",
            )
        return redirect("user_list")

    return render(request, "core/user_form.html", {"form": form})


@login_required
def user_update(request, pk):
    if request.user.role not in {
        User.Role.SUPER_ADMIN,
        User.Role.CONSULTANT,
        User.Role.ADMIN,
    }:
        return HttpResponseForbidden()

    users = User.objects.exclude(role=User.Role.SUPER_ADMIN)
    if request.user.role == User.Role.CONSULTANT:
        users = users.exclude(role=User.Role.CONSULTANT)
    fixed_office = None
    if request.user.role == User.Role.ADMIN:
        fixed_office = request.user.office
        if fixed_office is None:
            return HttpResponseForbidden()
        users = users.filter(office_id=fixed_office.pk)

    user = get_object_or_404(users, pk=pk)
    form = UserUpdateForm(
        request.POST if request.method == "POST" else None,
        request.FILES if request.method == "POST" else None,
        instance=user,
        fixed_office=fixed_office,
        can_promote_analyst=request.user.role == User.Role.SUPER_ADMIN,
        can_manage_consultants=request.user.role == User.Role.SUPER_ADMIN,
    )
    if request.method == "POST" and form.is_valid():
        previous_photo = user.profile_photo.name
        password_changed = bool(form.cleaned_data["password1"])
        user = form.save()
        record_system_log(
            request,
            f"Edit user + {user.pk}",
            form.cleaned_data["user_log"],
            office=user.office,
        )
        if password_changed:
            record_system_log(
                request,
                f"Reset user password + {user.pk}",
                office=user.office,
            )
        if previous_photo and previous_photo != user.profile_photo.name:
            user.profile_photo.storage.delete(previous_photo)
        messages.success(request, f'O usuário “{user.username}” foi atualizado.')
        return redirect("user_list")

    return render(
        request,
        "core/user_form.html",
        {"form": form, "managed_user": user, "is_editing": True},
    )
