from ..models import User


def _has_global_access(user):
    return user.role in {User.Role.SUPER_ADMIN, User.Role.CONSULTANT}
