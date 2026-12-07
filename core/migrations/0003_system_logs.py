import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0002_company"),
    ]

    operations = [
        migrations.CreateModel(
            name="SystemLog",
            fields=[
                (
                    "id",
                    models.BigAutoField(primary_key=True, serialize=False),
                ),
                (
                    "actor_id",
                    models.CharField(max_length=64, verbose_name="ID do usuário"),
                ),
                (
                    "actor_name",
                    models.CharField(
                        default="",
                        max_length=255,
                        verbose_name="usuário",
                    ),
                ),
                (
                    "system_log",
                    models.TextField(verbose_name="Log do sistema"),
                ),
                (
                    "user_log",
                    models.TextField(blank=True, verbose_name="Log do usuário"),
                ),
                (
                    "created_at",
                    models.DateTimeField(
                        auto_now_add=True,
                        db_index=True,
                        verbose_name="data e hora",
                    ),
                ),
                (
                    "company",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="system_logs",
                        to="core.company",
                        verbose_name="empresa",
                    ),
                ),
            ],
            options={
                "verbose_name": "log do sistema",
                "verbose_name_plural": "logs do sistema",
                "ordering": ("-id",),
                "indexes": [
                    models.Index(
                        fields=["company", "-id"],
                        name="syslog_company_id_idx",
                    ),
                ],
            },
        ),
    ]
