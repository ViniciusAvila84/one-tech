from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from core.audit import record_system_log
from core.models import Office


class Command(BaseCommand):
    help = "Cria o usuário inicial do sistema, sem alterar contas existentes."

    def add_arguments(self, parser):
        parser.add_argument("--username", default="vinicius")
        parser.add_argument("--name", default="Vinicius")
        parser.add_argument(
            "--role",
            choices=("super_admin", "admin", "analyst"),
            default="super_admin",
        )
        parser.add_argument("--password", required=True)
        parser.add_argument(
            "--office-id",
            "--company-id",
            dest="office_id",
            help="UUID do escritório obrigatório para Administrador ou Analista.",
        )

    def handle(self, *args, **options):
        User = get_user_model()
        username = options["username"]
        if User.objects.filter(username=username).exists():
            self.stdout.write(
                self.style.WARNING(
                    f'O usuário "{username}" já existe; nenhuma alteração foi feita.'
                )
            )
            return

        password = options["password"]
        if not password:
            raise CommandError("A senha não pode ficar vazia.")

        role = options["role"]
        office = None
        if role != "super_admin":
            office_id = options.get("office_id")
            if not office_id:
                raise CommandError(
                    "Informe --office-id para vincular Administradores e Analistas."
                )
            try:
                office = Office.objects.get(pk=office_id)
            except (Office.DoesNotExist, TypeError, ValueError, ValidationError):
                raise CommandError("O escritório informado não foi encontrado.") from None

        user = User(
            username=username,
            first_name=options["name"],
            role=role,
            office=office,
            must_change_password=role != "super_admin",
            is_staff=role == "super_admin",
            is_superuser=role == "super_admin",
        )
        user.set_password(password)
        user.save()
        record_system_log(
            None,
            f"Create user + {user.pk}",
            actor_id="System",
            office=office,
        )
        self.stdout.write(
            self.style.SUCCESS(f'Usuário inicial "{username}" criado com sucesso.')
        )
