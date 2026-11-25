"""Create the key pair used to send Web Push reminders (run once per site).

    python manage.py generate_vapid_keys --email you@yourdomain.com

Writes vapid_keys.json next to manage.py (it is git-ignored). In production you
can instead set the VAPID_PUBLIC_KEY / VAPID_PRIVATE_KEY / VAPID_ADMIN_EMAIL
environment variables to the values this command prints.
"""
import base64
import json

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


def b64url(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


class Command(BaseCommand):
    help = "Generate the VAPID key pair for Web Push reminders and save it to vapid_keys.json."

    def add_arguments(self, parser):
        parser.add_argument("--email", default="admin@example.com",
                            help="Contact email for push services (use a real address you own).")
        parser.add_argument("--force", action="store_true", help="Replace existing keys.")

    def handle(self, *args, email, force, **options):
        path = settings.BASE_DIR / "vapid_keys.json"
        if path.exists() and not force:
            raise CommandError(
                f"{path.name} already exists. Replacing it stops existing devices from receiving reminders "
                "until they turn notifications on again. Use --force if you really want that."
            )
        key = ec.generate_private_key(ec.SECP256R1())
        private_raw = key.private_numbers().private_value.to_bytes(32, "big")
        public_raw = key.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint,
        )
        data = {"public_key": b64url(public_raw), "private_key": b64url(private_raw), "admin_email": email}
        path.write_text(json.dumps(data, indent=2))
        self.stdout.write(self.style.SUCCESS(f"Saved Web Push keys to {path.name} (keep it private, it is git-ignored)."))
        self.stdout.write("Restart the server so it picks up the keys.")
