from django.core.exceptions import ValidationError
from django.db import models


class SystemLog(models.Model):
    id = models.BigAutoField(primary_key=True)
    actor_id = models.CharField("ID do usuário", max_length=64)
    actor_name = models.CharField("usuário", max_length=255, default="")
    company = models.ForeignKey(
        "Company",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_index=False,
        related_name="system_logs",
        verbose_name="empresa",
    )
    system_log = models.TextField("Log do sistema")
    user_log = models.TextField("Log do usuário", blank=True)
    created_at = models.DateTimeField(
        "data e hora",
        auto_now_add=True,
        db_index=True,
    )

    class Meta:
        ordering = ("-id",)
        indexes = [
            models.Index(
                fields=("company", "-id"),
                name="syslog_company_id_idx",
            ),
        ]
        verbose_name = "log do sistema"
        verbose_name_plural = "logs do sistema"

    def __str__(self):
        return f"{self.id} - {self.actor_name or self.actor_id}: {self.system_log}"

    def delete(self, *args, **kwargs):
        raise ValidationError("Logs do sistema não podem ser excluídos.")
