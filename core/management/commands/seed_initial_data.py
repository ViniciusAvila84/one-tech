from getpass import getpass

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from core.seeders import seed_statuses


class Command(BaseCommand):
    help = "Cria os status padrão e o Super Admin inicial de forma idempotente."

    def add_arguments(self, parser):
        parser.add_argument("--username", default="vinicius")
        parser.add_argument("--name", default="Vinicius")
        parser.add_argument("--superuser-password")

    def handle(self, *args, **options):
        password = options["superuser_password"]
        if password is None:
            password = getpass("Senha do Super Admin inicial: ")
            confirmation = getpass("Confirme a senha: ")
            if not password:
                raise CommandError("A senha não pode ficar vazia.")
            if password != confirmation:
                raise CommandError("As senhas não conferem.")

        seed_statuses()
        call_command(
            "bootstrap_user",
            username=options["username"],
            name=options["name"],
            role="super_admin",
            password=password,
            stdout=self.stdout,
            stderr=self.stderr,
        )
