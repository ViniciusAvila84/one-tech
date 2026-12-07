from django.db import DEFAULT_DB_ALIAS

from .models import ACTIVE_STATUS_ID, Status


STATUSES = (
    ("active", "Ativo", "Registro em uso.", 10),
    ("production", "Em produção", "Registro em operação.", 20),
    ("pending", "Pendente", "Aguardando análise ou conclusão.", 30),
    ("waiting", "Aguardando", "Aguardando uma ação ou retorno.", 40),
    ("disabled", "Desativado", "Registro desativado.", 50),
    ("canceled", "Cancelado", "Registro cancelado.", 60),
)


def seed_statuses(using=DEFAULT_DB_ALIAS):
    for code, name, description, sort_order in STATUSES:
        defaults = {
            "name": name,
            "description": description,
            "sort_order": sort_order,
        }
        if code == "active":
            defaults["id"] = ACTIVE_STATUS_ID
        Status.objects.using(using).get_or_create(code=code, defaults=defaults)


def seed_statuses_after_migrate(sender, using, **kwargs):
    seed_statuses(using=using)
