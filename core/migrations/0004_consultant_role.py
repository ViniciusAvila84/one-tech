from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0003_system_logs"),
    ]

    operations = [
        migrations.AlterField(
            model_name="user",
            name="role",
            field=models.CharField(
                choices=[
                    ("super_admin", "Super Admin"),
                    ("consultant", "Consultor"),
                    ("admin", "Administrador"),
                    ("analyst", "Analista"),
                ],
                default="analyst",
                max_length=20,
                verbose_name="nível de acesso",
            ),
        ),
        migrations.RemoveConstraint(
            model_name="user",
            name="user_company_required_unless_superadmin",
        ),
        migrations.AddConstraint(
            model_name="user",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(role="super_admin")
                    | models.Q(role="consultant", company__isnull=True)
                    | models.Q(
                        role__in=("admin", "analyst"),
                        company__isnull=False,
                    )
                ),
                name="user_company_required_for_company_roles",
            ),
        ),
    ]
