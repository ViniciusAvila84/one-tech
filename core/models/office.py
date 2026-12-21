import uuid

from django.core.validators import FileExtensionValidator
from django.db import models

from .files import office_logo_upload_to, validate_company_logo
from .status import Status, get_active_status_id


class Office(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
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
    fiscal_enabled = models.BooleanField("Fiscal", default=True)
    accounting_enabled = models.BooleanField("Contábil", default=True)
    personnel_enabled = models.BooleanField("Pessoal", default=True)
    status = models.ForeignKey(
        Status,
        on_delete=models.PROTECT,
        default=get_active_status_id,
        related_name="offices",
        verbose_name="status",
    )
    logo = models.ImageField(
        "logo do escritório",
        upload_to=office_logo_upload_to,
        max_length=255,
        blank=True,
        validators=[
            FileExtensionValidator(["jpg", "jpeg", "png", "webp"]),
            validate_company_logo,
        ],
    )
    created_at = models.DateTimeField("criado em", auto_now_add=True)
    updated_at = models.DateTimeField("atualizado em", auto_now=True)

    class Meta:
        ordering = ("name", "id")
        verbose_name = "escritório"
        verbose_name_plural = "escritórios"

    def __str__(self):
        return self.name
