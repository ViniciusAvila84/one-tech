import uuid

from django.core.validators import FileExtensionValidator
from django.db import models

from .files import client_company_logo_upload_to, validate_company_logo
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
