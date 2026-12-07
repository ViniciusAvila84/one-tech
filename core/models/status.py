import uuid

from django.core.exceptions import ValidationError
from django.db import models

ACTIVE_STATUS_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")


class Status(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.SlugField("código", max_length=30, unique=True)
    name = models.CharField("nome", max_length=100)
    description = models.CharField("descrição", max_length=255, blank=True)
    created_at = models.DateTimeField("criado em", auto_now_add=True)
    sort_order = models.PositiveSmallIntegerField("ordem", default=0)

    class Meta:
        ordering = ("sort_order", "name")
        verbose_name = "status"
        verbose_name_plural = "status"

    def __str__(self):
        return self.name

    def delete(self, *args, **kwargs):
        raise ValidationError("Status não pode ser excluído.")


def get_active_status_id():
    return ACTIVE_STATUS_ID
