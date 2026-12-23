from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render

from ..access import manageable_segments, manageable_teams
from ..audit import record_system_log
from ..forms.teams import ServiceTeamForm
from ..models import User


def _can_manage_teams(user):
    return user.role in {
        User.Role.SUPER_ADMIN,
        User.Role.CONSULTANT,
        User.Role.ADMIN,
        User.Role.MANAGER,
    }


def _fixed_office(user):
    if user.role in {User.Role.ADMIN, User.Role.MANAGER}:
        return user.office if user.office_id else None
    return None


@login_required
def team_list(request):
    if not _can_manage_teams(request.user):
        return HttpResponseForbidden()
    teams = manageable_teams(request.user)
    return render(
        request,
        "core/team_list.html",
        {
            "teams": teams,
            "can_create": (
                request.user.role != User.Role.MANAGER
                or bool(set(manageable_segments(request.user)))
            ),
            "show_office": request.user.role in {
                User.Role.SUPER_ADMIN, User.Role.CONSULTANT
            },
        },
    )


@login_required
def team_create(request):
    if not _can_manage_teams(request.user):
        return HttpResponseForbidden()
    fixed_office = _fixed_office(request.user)
    if request.user.role in {User.Role.ADMIN, User.Role.MANAGER} and not fixed_office:
        return HttpResponseForbidden()
    if request.user.role == User.Role.MANAGER and not set(
        manageable_segments(request.user)
    ):
        return HttpResponseForbidden()

    form = ServiceTeamForm(
        request.POST if request.method == "POST" else None,
        actor=request.user,
        fixed_office=fixed_office,
    )
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            team = form.save()
            record_system_log(
                request,
                f"Create service team + {team.pk}",
                form.cleaned_data["user_log"],
                office=team.office,
            )
        messages.success(request, f'A equipe “{team.name}” foi criada.')
        return redirect("team_list")
    return render(request, "core/team_form.html", {"form": form})


@login_required
def team_update(request, pk):
    if not _can_manage_teams(request.user):
        return HttpResponseForbidden()
    team = get_object_or_404(manageable_teams(request.user), pk=pk)
    fixed_office = _fixed_office(request.user)
    form = ServiceTeamForm(
        request.POST if request.method == "POST" else None,
        instance=team,
        actor=request.user,
        fixed_office=fixed_office,
    )
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            team = form.save()
            record_system_log(
                request,
                f"Edit service team + {team.pk}",
                form.cleaned_data["user_log"],
                office=team.office,
            )
        messages.success(request, f'A equipe “{team.name}” foi atualizada.')
        return redirect("team_list")
    return render(
        request,
        "core/team_form.html",
        {"form": form, "team": team, "is_editing": True},
    )
