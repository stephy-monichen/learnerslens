import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Create the initial deployment admin from environment variables, if configured."

    def handle(self, *args, **options):
        username = os.environ.get("BOOTSTRAP_SUPERUSER_USERNAME", "").strip()
        password = os.environ.get("BOOTSTRAP_SUPERUSER_PASSWORD", "")
        email = os.environ.get("BOOTSTRAP_SUPERUSER_EMAIL", "").strip()
        if not username or not password:
            self.stdout.write("No bootstrap admin configured; skipping.")
            return

        user_model = get_user_model()
        existing = user_model.objects.filter(**{user_model.USERNAME_FIELD: username}).first()
        if existing:
            if not existing.is_superuser:
                raise CommandError("The bootstrap username exists but is not a superuser.")
            self.stdout.write("Bootstrap admin already exists; skipping.")
            return

        user_model.objects.create_superuser(
            **{user_model.USERNAME_FIELD: username},
            email=email,
            password=password,
        )
        self.stdout.write("Bootstrap admin created.")
