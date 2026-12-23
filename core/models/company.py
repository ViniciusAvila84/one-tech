import uuid

from django.core.validators import FileExtensionValidator
from django.core.exceptions import ValidationError
from django.db import models, transaction

from ..file_management import copy_file_to_directory, delete_unreferenced_file
from .files import (
    client_company_logo_directory,
    client_company_logo_upload_to,
    validate_company_logo,
)
from .office import Office
from .status import Status, get_active_status_id


class Company(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    office = models.ForeignKey(
        Office,
        on_delete=models.PROTECT,
        related_name="client_companies",
        verbose_name="escritório",
    )
    name = models.CharField("nome cadastrado", max_length=255)
    trade_name = models.CharField("nome fantasia", max_length=255, blank=True)
    cnpj = models.CharField("CNPJ", max_length=18, blank=True)
    email = models.EmailField("e-mail", blank=True)
    phone = models.CharField("telefone", max_length=30, blank=True)
    postal_code = models.CharField("CEP", max_length=9, blank=True)
    street = models.CharField("logradouro", max_length=255, blank=True)
    number = models.CharField("número", max_length=30, blank=True)
    complement = models.CharField("complemento", max_length=150, blank=True)
    neighborhood = models.CharField("bairro", max_length=150, blank=True)
    city = models.CharField("cidade", max_length=150, blank=True)
    state = models.CharField("UF", max_length=2, blank=True)
    status = models.ForeignKey(
        Status,
        on_delete=models.PROTECT,
        default=get_active_status_id,
        related_name="client_companies",
        verbose_name="status",
    )
    logo = models.ImageField(
        "logo da empresa",
        upload_to=client_company_logo_upload_to,
        max_length=255,
        blank=True,
        validators=[
            FileExtensionValidator(["jpg", "jpeg", "png", "webp"]),
            validate_company_logo,
        ],
    )
    created_at = models.DateTimeField("criada em", auto_now_add=True)
    updated_at = models.DateTimeField("atualizada em", auto_now=True)

    class Meta:
        ordering = ("name", "id")
        verbose_name = "empresa cliente"
        verbose_name_plural = "empresas clientes"

    def __str__(self):
        return self.name

    def clean(self):
        super().clean()
        if not self._state.adding and self.office_id:
            previous_office = type(self).objects.filter(pk=self.pk).values_list(
                "office_id", flat=True
            ).first()
            if previous_office != self.office_id:
                if self.contacts.exists():
                    raise ValidationError(
                        {"office": "Não é possível transferir uma empresa com contatos vinculados."}
                    )
                if self.team_assignments.exists():
                    raise ValidationError(
                        {"office": "Remova a empresa das equipes antes de transferi-la."}
                    )

    def save(self, *args, **kwargs):
        update_fields = kwargs.get("update_fields")
        may_change_office = update_fields is None or bool(
            {"office", "office_id"} & set(update_fields)
        )
        using = kwargs.get("using") or self._state.db or "default"
        with transaction.atomic(using=using):
            old_name = None
            if not self._state.adding and may_change_office:
                previous = (
                    type(self).objects.using(using).select_for_update()
                    .filter(pk=self.pk).values("office_id", "logo").first()
                )
                if previous and previous["office_id"] != self.office_id:
                    if self.contacts.using(using).exists():
                        raise ValidationError(
                            {"office": "Não é possível transferir uma empresa com contatos vinculados."}
                        )
                    if self.team_assignments.using(using).exists():
                        raise ValidationError(
                            {"office": "Remova a empresa das equipes antes de transferi-la."}
                        )
                    old_name = previous["logo"]
                    if old_name and old_name == self.logo.name:
                        copied = copy_file_to_directory(
                            self.logo, client_company_logo_directory(self)
                        )
                        if copied and update_fields is not None:
                            kwargs["update_fields"] = set(update_fields) | {"logo"}
            super().save(*args, **kwargs)
            if old_name and old_name != self.logo.name:
                transaction.on_commit(
                    lambda: delete_unreferenced_file(self.logo.storage, old_name),
                    using=using,
                )
