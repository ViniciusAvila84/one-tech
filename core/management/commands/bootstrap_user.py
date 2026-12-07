from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from core.audit import record_system_log
from core.models import Company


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
            "--company-id",
            help="UUID da empresa obrigatória para Administrador ou Analista.",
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
        company = None
        if role != "super_admin":
            company_id = options.get("company_id")
            if not company_id:
                raise CommandError(
                    "Informe --company-id para vincular Administradores e Analistas."
                )
            try:
                company = Company.objects.get(pk=company_id)
            except (Company.DoesNotExist, TypeError, ValueError, ValidationError):
                raise CommandError("A empresa informada não foi encontrada.") from None

        user = User(
            username=username,
            first_name=options["name"],
            role=role,
            company=company,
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
            company=company,
        )
        self.stdout.write(
            self.style.SUCCESS(f'Usuário inicial "{username}" criado com sucesso.')
        )
