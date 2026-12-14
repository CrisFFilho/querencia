from django.apps import AppConfig


class CaixasConfig(AppConfig):
    name = "caixas"
    verbose_name = "Caixas"

    def ready(self):
        from . import sinais  # noqa: F401
