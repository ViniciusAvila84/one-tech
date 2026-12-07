from uuid import UUID

from .models import SystemLog, User


def record_system_log(
    request,
    message,
    user_message="",
    actor_id=None,
    company=None,
):
    user = getattr(request, "user", None)
    authenticated_user = (
        user if user and user.is_authenticated else None
    )
    if actor_id is None:
        actor_id = str(authenticated_user.pk) if authenticated_user else "System"

    actor_user = authenticated_user
    if actor_user is None or str(actor_user.pk) != str(actor_id):
        try:
            actor_uuid = UUID(str(actor_id))
        except (TypeError, ValueError):
            actor_uuid = None
        if actor_uuid is not None:
            actor_user = User.objects.filter(pk=actor_uuid).first()

    if actor_id == "System":
        actor_name = "Sistema"
    elif actor_user:
        actor_name = actor_user.get_full_name().strip() or actor_user.get_username()
    else:
        actor_name = str(actor_id)

    if company is not None:
        company_id = getattr(company, "pk", company)
    elif actor_user is not None:
        company_id = actor_user.company_id
    else:
        company_id = getattr(user, "company_id", None)
    SystemLog.objects.create(
        actor_id=actor_id,
        actor_name=actor_name,
        company_id=company_id,
        system_log=message,
        user_log=user_message,
    )
    if request is not None:
        request._system_log_recorded = True
