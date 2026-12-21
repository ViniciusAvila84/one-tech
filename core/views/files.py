import mimetypes

from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404

from ..models import Company, Office, User
from .permissions import _has_global_access


def _private_file_response(file_field):
    if not file_field:
        raise Http404

    try:
        content = file_field.open("rb")
    except FileNotFoundError as error:
        raise Http404 from error

    response = FileResponse(
        content,
        content_type=mimetypes.guess_type(file_field.name)[0]
        or "application/octet-stream",
    )
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


@login_required
def company_logo(request, pk):
    companies = Company.objects.all()
    if not _has_global_access(request.user):
        if not request.user.office_id:
            raise Http404
        companies = companies.filter(office_id=request.user.office_id)

    company = get_object_or_404(companies, pk=pk)
    return _private_file_response(company.logo)


@login_required
def office_logo(request, pk):
    offices = Office.objects.all()
    if not _has_global_access(request.user):
        if not request.user.office_id:
            raise Http404
        offices = offices.filter(pk=request.user.office_id)

    office = get_object_or_404(offices, pk=pk)
    return _private_file_response(office.logo)


@login_required
def user_profile_photo(request, pk):
    users = User.objects.all()
    if not _has_global_access(request.user):
        allowed_users = Q(pk=request.user.pk)
        if request.user.office_id:
            allowed_users |= Q(office_id=request.user.office_id)
        users = users.filter(allowed_users)

    user = get_object_or_404(users, pk=pk)
    return _private_file_response(user.profile_photo)
