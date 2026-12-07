import uuid

import core.models
import django.core.validators
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="Company",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "name",
                    models.CharField(max_length=255, verbose_name="nome cadastrado"),
                ),
                (
                    "trade_name",
                    models.CharField(
                        blank=True,
                        max_length=255,
                        verbose_name="nome fantasia",
                    ),
                ),
                (
                    "cnpj",
                    models.CharField(blank=True, max_length=18, verbose_name="CNPJ"),
                ),
                (
                    "email",
                    models.EmailField(blank=True, max_length=254, verbose_name="e-mail"),
                ),
                (
                    "phone",
                    models.CharField(blank=True, max_length=30, verbose_name="telefone"),
                ),
                (
                    "postal_code",
                    models.CharField(blank=True, max_length=9, verbose_name="CEP"),
                ),
                (
                    "street",
                    models.CharField(
                        blank=True,
                        max_length=255,
                        verbose_name="logradouro",
                    ),
                ),
                (
                    "number",
                    models.CharField(blank=True, max_length=30, verbose_name="número"),
                ),
                (
                    "complement",
                    models.CharField(
                        blank=True,
                        max_length=150,
                        verbose_name="complemento",
                    ),
                ),
                (
                    "neighborhood",
                    models.CharField(
                        blank=True,
                        max_length=150,
                        verbose_name="bairro",
                    ),
                ),
                (
                    "city",
                    models.CharField(blank=True, max_length=150, verbose_name="cidade"),
                ),
                ("state", models.CharField(blank=True, max_length=2, verbose_name="UF")),
                (
                    "logo",
                    models.ImageField(
                        blank=True,
                        max_length=255,
                        upload_to=core.models.company_logo_upload_to,
                        validators=[
                            django.core.validators.FileExtensionValidator(
                                ["jpg", "jpeg", "png", "webp"]
                            ),
                            core.models.validate_company_logo,
                        ],
                        verbose_name="logo da empresa",
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="criada em")),
                ("updated_at", models.DateTimeField(auto_now=True, verbose_name="atualizada em")),
                (
                    "status",
                    models.ForeignKey(
                        default=core.models.get_active_status_id,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="companies",
                        to="core.status",
                        verbose_name="status",
                    ),
                ),
            ],
            options={
                "verbose_name": "empresa",
                "verbose_name_plural": "empresas",
                "ordering": ("name", "id"),
            },
        ),
        migrations.AddField(
            model_name="user",
            name="company",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="users",
                to="core.company",
                verbose_name="empresa",
            ),
        ),
        migrations.AddConstraint(
            model_name="user",
            constraint=models.CheckConstraint(
                condition=models.Q(role="super_admin")
                | models.Q(company__isnull=False),
                name="user_company_required_unless_superadmin",
            ),
        ),
    ]
