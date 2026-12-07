from django.core.management import call_command
from django.core.management.base import BaseCommand

from core.seeders import seed_statuses


class Command(BaseCommand):
    help = "Cria os status padrão e o Super Admin inicial de forma idempotente."

    def add_arguments(self, parser):
        parser.add_argument("--username", default="vinicius")
        parser.add_argument("--name", default="Vinicius")
        parser.add_argument("--superuser-password", required=True)

    def handle(self, *args, **options):
        seed_statuses()
        call_command(
            "bootstrap_user",
            username=options["username"],
            name=options["name"],
            role="super_admin",
            password=options["superuser_password"],
            stdout=self.stdout,
            stderr=self.stderr,
        )
