from django.apps import AppConfig


class BillingConfig(AppConfig):
    """Configure the billing application."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "billing"
