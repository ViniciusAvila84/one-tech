from django.apps import AppConfig
from django.db.models.signals import post_migrate


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"

    def ready(self):
        from . import signals
        from .seeders import seed_statuses_after_migrate

        post_migrate.connect(
            seed_statuses_after_migrate,
            sender=self,
            dispatch_uid="core.seed_status_catalog",
        )
