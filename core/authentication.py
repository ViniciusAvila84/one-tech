from django.contrib.auth.backends import ModelBackend

from .models import User


class OneTechAuthenticationBackend(ModelBackend):
    def user_can_authenticate(self, user):
        return user.role != User.Role.CONTACT and super().user_can_authenticate(user)
