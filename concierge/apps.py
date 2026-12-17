from django.apps import AppConfig


class ConciergeConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "concierge"

    def ready(self):
        import concierge.signals  # noqa