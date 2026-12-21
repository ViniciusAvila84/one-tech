import core.models
import django.db.models.deletion
import uuid
from django.core.validators import FileExtensionValidator
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0004_consultant_role"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="user",
            name="user_company_required_for_company_roles",
        ),
        migrations.RemoveIndex(
            model_name="systemlog",
            name="syslog_company_id_idx",
        ),
        migrations.RenameModel(
            old_name="Company",
            new_name="Office",
        ),
        migrations.RenameField(
            model_name="user",
            old_name="company",
            new_name="office",
        ),
        migrations.RenameField(
            model_name="systemlog",
            old_name="company",
            new_name="office",
        ),
        migrations.AlterModelOptions(
            name="office",
            options={
                "ordering": ("name", "id"),
                "verbose_name": "escritório",
                "verbose_name_plural": "escritórios",
            },
        ),
        migrations.AlterField(
            model_name="office",
            name="status",
            field=models.ForeignKey(
                default=core.models.get_active_status_id,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="offices",
                to="core.status",
                verbose_name="status",
            ),
        ),
        migrations.AlterField(
            model_name="office",
            name="logo",
            field=models.ImageField(
                blank=True,
                max_length=255,
                upload_to=core.models.office_logo_upload_to,
                validators=[
                    FileExtensionValidator(["jpg", "jpeg", "png", "webp"]),
                    core.models.validate_company_logo,
                ],
                verbose_name="logo do escritório",
            ),
        ),
        migrations.AlterField(
            model_name="office",
            name="created_at",
            field=models.DateTimeField(auto_now_add=True, verbose_name="criado em"),
        ),
        migrations.AlterField(
            model_name="office",
            name="updated_at",
            field=models.DateTimeField(auto_now=True, verbose_name="atualizado em"),
        ),
        migrations.AlterField(
            model_name="user",
            name="office",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="users",
                to="core.office",
                verbose_name="escritório",
            ),
        ),
        migrations.AlterField(
            model_name="systemlog",
            name="office",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="system_logs",
                to="core.office",
                verbose_name="escritório",
            ),
        ),
        migrations.RunSQL(
            sql=(
                'DROP INDEX IF EXISTS "core_company_status_id_ef68cc89";',
                'CREATE INDEX IF NOT EXISTS "core_office_status_id_0164173b" '
                'ON "core_office" ("status_id");',
            ),
            reverse_sql=(
                'DROP INDEX IF EXISTS "core_office_status_id_0164173b";',
                'CREATE INDEX IF NOT EXISTS "core_company_status_id_ef68cc89" '
                'ON "core_office" ("status_id");',
            ),
        ),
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
                    models.CharField(
                        max_length=255,
                        verbose_name="nome cadastrado",
                    ),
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
                    models.CharField(
                        blank=True,
                        max_length=18,
                        verbose_name="CNPJ",
                    ),
                ),
                (
                    "email",
                    models.EmailField(
                        blank=True,
                        max_length=254,
                        verbose_name="e-mail",
                    ),
                ),
                (
                    "phone",
                    models.CharField(
                        blank=True,
                        max_length=30,
                        verbose_name="telefone",
                    ),
                ),
                (
                    "postal_code",
                    models.CharField(
                        blank=True,
                        max_length=9,
                        verbose_name="CEP",
                    ),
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
                    models.CharField(
                        blank=True,
                        max_length=30,
                        verbose_name="número",
                    ),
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
                    models.CharField(
                        blank=True,
                        max_length=150,
                        verbose_name="cidade",
                    ),
                ),
                (
                    "state",
                    models.CharField(
                        blank=True,
                        max_length=2,
                        verbose_name="UF",
                    ),
                ),
                (
                    "logo",
                    models.ImageField(
                        blank=True,
                        max_length=255,
                        upload_to=core.models.client_company_logo_upload_to,
                        validators=[
                            FileExtensionValidator(["jpg", "jpeg", "png", "webp"]),
                            core.models.validate_company_logo,
                        ],
                        verbose_name="logo da empresa",
                    ),
                ),
                (
                    "created_at",
                    models.DateTimeField(
                        auto_now_add=True,
                        verbose_name="criada em",
                    ),
                ),
                (
                    "updated_at",
                    models.DateTimeField(
                        auto_now=True,
                        verbose_name="atualizada em",
                    ),
                ),
                (
                    "office",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="client_companies",
                        to="core.office",
                        verbose_name="escritório",
                    ),
                ),
                (
                    "status",
                    models.ForeignKey(
                        default=core.models.get_active_status_id,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="client_companies",
                        to="core.status",
                        verbose_name="status",
                    ),
                ),
            ],
            options={
                "verbose_name": "empresa cliente",
                "verbose_name_plural": "empresas clientes",
                "ordering": ("name", "id"),
            },
        ),
        migrations.AddConstraint(
            model_name="user",
            constraint=models.CheckConstraint(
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
        ),
        migrations.AddIndex(
            model_name="systemlog",
            index=models.Index(
                fields=["office", "-id"],
                name="syslog_office_id_idx",
            ),
        ),
    ]
