import mimetypes

from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404

from ..models import Company, User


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
    if request.user.role != User.Role.SUPER_ADMIN:
        if not request.user.company_id:
            raise Http404
        companies = companies.filter(pk=request.user.company_id)

    company = get_object_or_404(companies, pk=pk)
    return _private_file_response(company.logo)


@login_required
def user_profile_photo(request, pk):
    users = User.objects.all()
    if request.user.role != User.Role.SUPER_ADMIN:
        allowed_users = Q(pk=request.user.pk)
        if request.user.company_id:
            allowed_users |= Q(company_id=request.user.company_id)
        users = users.filter(allowed_users)

    user = get_object_or_404(users, pk=pk)
    return _private_file_response(user.profile_photo)
