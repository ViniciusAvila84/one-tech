from django.db import migrations, models
from django.utils.text import slugify


def populate_storage_paths(apps, schema_editor):
    Office = apps.get_model("core", "Office")
    for office in Office.objects.using(schema_editor.connection.alias).iterator():
        slug = slugify(office.name)[:48].strip("-") or "escritorio"
        timestamp = office.created_at.strftime("%Y%m%d-%H%M%S")
        office.storage_path = f"offices/{slug}-{timestamp}-{office.pk.hex}"
        office.save(update_fields=["storage_path"])


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0006_office_departments"),
    ]

    operations = [
        migrations.AddField(
            model_name="office",
            name="storage_path",
            field=models.CharField(
                editable=False, max_length=130, null=True, verbose_name="pasta de arquivos"
            ),
        ),
        migrations.RunPython(populate_storage_paths, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="office",
            name="storage_path",
            field=models.CharField(
                editable=False, max_length=130, unique=True, verbose_name="pasta de arquivos"
            ),
        ),
    ]
