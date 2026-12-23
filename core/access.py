from .models import Company, ServiceTeam, User
def manageable_segments(user):
    if user.role != User.Role.MANAGER:
        return ()
    return ServiceTeam.objects.filter(members=user).values_list(
        "segment", flat=True
    ).distinct()


def manageable_teams(user):
    teams = ServiceTeam.objects.select_related("office").prefetch_related(
        "members", "companies"
    )
    if user.role in {User.Role.SUPER_ADMIN, User.Role.CONSULTANT}:
        return teams
    if user.role == User.Role.ADMIN and user.office_id:
        return teams.filter(office_id=user.office_id)
    if user.role == User.Role.MANAGER and user.office_id:
        return teams.filter(
            office_id=user.office_id,
            segment__in=manageable_segments(user),
        )
    return teams.none()


def visible_companies(user):
    companies = Company.objects.select_related("office", "status")
    if user.role in {User.Role.SUPER_ADMIN, User.Role.CONSULTANT}:
        return companies
    if user.role == User.Role.ADMIN and user.office_id:
        return companies.filter(office_id=user.office_id)
    if user.role in {User.Role.MANAGER, User.Role.ANALYST} and user.office_id:
        return companies.filter(
            office_id=user.office_id,
            service_teams__members=user,
        ).distinct()
    return companies.none()
