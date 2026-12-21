import uuid

from django.contrib.auth.models import AbstractUser, UserManager
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models, transaction

from ..file_management import copy_file_to_directory, delete_unreferenced_file
from .files import (
    profile_photo_upload_to,
    user_profile_directory,
    validate_profile_photo,
)
from .status import Status, get_active_status_id


class OneTechUserManager(UserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("role", "super_admin")
        return super().create_superuser(
            username,
            email=email,
            password=password,
            **extra_fields,
        )


class User(AbstractUser):
    LOGIN_ENABLED_STATUS_CODES = {"active", "production"}

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    class Role(models.TextChoices):
        SUPER_ADMIN = "super_admin", "Super Admin"
        CONSULTANT = "consultant", "Consultor"
        ADMIN = "admin", "Administrador"
        ANALYST = "analyst", "Analista"

    role = models.CharField(
        "nível de acesso",
        max_length=20,
        choices=Role.choices,
        default=Role.ANALYST,
    )
    status = models.ForeignKey(
        Status,
        on_delete=models.PROTECT,
        default=get_active_status_id,
        related_name="users",
        verbose_name="status",
    )
    office = models.ForeignKey(
        "Office",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="users",
        verbose_name="escritório",
    )
    must_change_password = models.BooleanField(
        "deve trocar a senha no próximo acesso",
        default=False,
        editable=False,
    )
    profile_photo = models.ImageField(
        "foto de perfil",
        upload_to=profile_photo_upload_to,
        max_length=255,
        blank=True,
        validators=[
            FileExtensionValidator(["jpg", "jpeg", "png", "webp"]),
            validate_profile_photo,
        ],
    )
    objects = OneTechUserManager()

    class Meta:
        verbose_name = "usuário"
        verbose_name_plural = "usuários"
        constraints = (
            models.CheckConstraint(
                condition=(
                    models.Q(role="super_admin")
                    | models.Q(role="consultant", office__isnull=True)
                    | models.Q(
                        role__in=("admin", "analyst"),
                        office__isnull=False,
                    )
                ),
                name="user_office_required_for_office_roles",
            ),
        )

    def clean(self):
        super().clean()
        if self.role == self.Role.CONSULTANT and self.office_id:
            raise ValidationError(
                {"office": "Consultores não podem ser vinculados a um escritório."}
            )
        if (
            self.role not in {self.Role.SUPER_ADMIN, self.Role.CONSULTANT}
            and not self.office_id
        ):
            raise ValidationError({"office": "Vincule o usuário a um escritório."})

    def save(self, *args, **kwargs):
        update_fields = kwargs.get("update_fields")
        if update_fields is not None:
            update_fields = set(update_fields)

        if self.role == self.Role.CONSULTANT:
            self.is_staff = True
            self.is_superuser = False
            if update_fields is not None:
                update_fields.update({"is_staff", "is_superuser"})
        elif self.role != self.Role.SUPER_ADMIN:
            self.is_staff = False
            self.is_superuser = False
            if update_fields is not None:
                update_fields.update({"is_staff", "is_superuser"})

        if update_fields is not None:
            kwargs["update_fields"] = update_fields
        status_will_be_saved = update_fields is None or bool(
            {"status", "status_id"} & update_fields
        )
        if self.status_id and self._state.adding:
            if self.status.code not in self.LOGIN_ENABLED_STATUS_CODES:
                self.is_active = False
        elif self.status_id and status_will_be_saved:
            previous_status_id = type(self).objects.filter(pk=self.pk).values_list(
                "status_id", flat=True
            ).first()
            if previous_status_id != self.status_id:
                self.is_active = (
                    self.status.code in self.LOGIN_ENABLED_STATUS_CODES
                )
                if update_fields is not None:
                    kwargs["update_fields"] = update_fields | {"is_active"}
        using = kwargs.get("using") or self._state.db or "default"
        may_change_office = update_fields is None or bool(
            {"office", "office_id"} & update_fields
        )
        with transaction.atomic(using=using):
            old_name = None
            if not self._state.adding and may_change_office:
                previous = (
                    type(self).objects.using(using).select_for_update()
                    .filter(pk=self.pk).values("office_id", "profile_photo").first()
                )
                if previous and previous["office_id"] != self.office_id:
                    old_name = previous["profile_photo"]
                    if old_name and old_name == self.profile_photo.name:
                        copied = copy_file_to_directory(
                            self.profile_photo, user_profile_directory(self)
                        )
                        if copied and update_fields is not None:
                            kwargs["update_fields"] = (
                                set(kwargs["update_fields"]) | {"profile_photo"}
                            )
            super().save(*args, **kwargs)
            if old_name and old_name != self.profile_photo.name:
                transaction.on_commit(
                    lambda: delete_unreferenced_file(
                        self.profile_photo.storage, old_name
                    ),
                    using=using,
                )

    def __str__(self):
        return self.get_full_name() or self.username
