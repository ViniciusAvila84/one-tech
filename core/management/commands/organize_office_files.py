from pathlib import Path

from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.audit import record_system_log
from core.file_management import copy_file_to_directory, delete_unreferenced_file
from core.models import Company, Office, User
from core.models.files import (
    client_company_logo_directory,
    ensure_office_directory,
    user_profile_directory,
)


def files_for_office(office):
    yield Office, office.pk, "logo"
    for pk in Company.objects.filter(office=office).values_list("pk", flat=True).iterator():
        yield Company, pk, "logo"
    for pk in User.objects.filter(office=office).values_list("pk", flat=True).iterator():
        yield User, pk, "profile_photo"


def target_directory(instance, field_name):
    if isinstance(instance, Office):
        return f"{instance.storage_path}/logos"
    if field_name == "profile_photo":
        return user_profile_directory(instance)
    return client_company_logo_directory(instance)


class Command(BaseCommand):
    help = "Organiza os arquivos existentes nas pastas dos escritórios."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Verifica os arquivos sem alterar o banco ou o armazenamento.",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        for office in Office.objects.iterator():
            for model, pk, field_name in files_for_office(office):
                instance = model.objects.get(pk=pk)
                field = getattr(instance, field_name)
                if field and not field.storage.exists(field.name):
                    raise CommandError(
                        f"Arquivo não encontrado para {model._meta.label} {pk}: "
                        f"{field.name}"
                    )

        moved = 0
        for office in Office.objects.iterator():
            if not dry_run:
                directory_existed = Path(default_storage.path(office.storage_path)).is_dir()
                ensure_office_directory(office.storage_path)
                if not directory_existed:
                    record_system_log(
                        None,
                        f"Create escritório directory + {office.pk}",
                        actor_id="System",
                        office=office,
                    )
            for model, pk, field_name in files_for_office(office):
                with transaction.atomic():
                    instance = model.objects.select_for_update().get(pk=pk)
                    if not isinstance(instance, Office) and instance.office_id != office.pk:
                        continue
                    field = getattr(instance, field_name)
                    directory = target_directory(instance, field_name)
                    if not field or field.name.startswith(f"{directory}/"):
                        continue
                    if dry_run:
                        moved += 1
                        continue
                    old_name = copy_file_to_directory(field, directory)
                    model.objects.filter(pk=pk).update(**{field_name: field.name})
                    record_system_log(
                        None,
                        f"Organize {model._meta.model_name} file + {pk}",
                        actor_id="System",
                        office=office,
                    )
                    transaction.on_commit(
                        lambda storage=field.storage, name=old_name: (
                            delete_unreferenced_file(storage, name)
                        )
                    )
                    moved += 1

        if dry_run:
            self.stdout.write(f"{moved} arquivo(s) precisam ser transferidos.")
        else:
            self.stdout.write(self.style.SUCCESS(f"{moved} arquivo(s) transferidos."))
