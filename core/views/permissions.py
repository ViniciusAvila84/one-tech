from ..models import User


def _is_super_admin(user):
    return user.role == User.Role.SUPER_ADMIN
