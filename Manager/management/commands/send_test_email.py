"""Check that TaskMaster can really send email (used by "Forgot password?").

    python manage.py send_test_email you@example.com

Shows which mail account is used, sends one short test email and explains the
most common problems in plain words.
"""
import smtplib
import socket

from django.conf import settings
from django.core.mail import EmailMultiAlternatives, get_connection
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.core.exceptions import ValidationError


class Command(BaseCommand):
    help = "Send a test email to check the mail settings used by 'Forgot password?'."

    def add_arguments(self, parser):
        parser.add_argument("to", help="Address to send the test email to")

    def handle(self, *args, to, **options):
        try:
            validate_email(to)
        except ValidationError:
            raise CommandError(f"'{to}' is not a valid email address.")

        smtp = settings.EMAIL_BACKEND.endswith("smtp.EmailBackend")
        self.stdout.write("Mail settings")
        self.stdout.write(f"  Sending with : {'SMTP server' if smtp else settings.EMAIL_BACKEND.rsplit('.', 2)[-2] + ' (not really sent)'}")
        if smtp:
            security = "SSL" if settings.EMAIL_USE_SSL else ("TLS" if settings.EMAIL_USE_TLS else "none")
            self.stdout.write(f"  Server       : {settings.EMAIL_HOST}:{settings.EMAIL_PORT} (security: {security})")
            self.stdout.write(f"  Log in as    : {settings.EMAIL_HOST_USER or '(no login)'}")
            self.stdout.write(f"  Password set : {'yes' if settings.EMAIL_HOST_PASSWORD else 'no'}")
        self.stdout.write(f"  From         : {settings.DEFAULT_FROM_EMAIL}")
        self.stdout.write(f"  To           : {to}\n")

        password = settings.EMAIL_HOST_PASSWORD or ""
        if smtp and (not password or "PASTE" in password.upper() or password.startswith("your-")):
            raise CommandError(
                "The app password in email_settings.json hasn't been filled in yet.\n"
                "  • Gmail: create one at https://myaccount.google.com/apppasswords (needs 2-Step Verification),\n"
                "    paste it as \"password\", save the file and run this command again.")

        if not smtp:
            self.stdout.write(self.style.WARNING(
                "No mail server is set up, so emails are only printed in this window.\n"
                "To send real emails, copy email_settings.example.json to email_settings.json\n"
                "and fill in your mail account (see the instructions inside the file)."))

        message = EmailMultiAlternatives(
            subject="TaskMaster test email",
            body="This is a test from TaskMaster. If you can read it, password reset emails will arrive too.",
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[to],
            connection=get_connection(fail_silently=False),
        )
        message.attach_alternative(
            "<p style='font-family:Arial,sans-serif'>This is a test from <b>TaskMaster</b>. "
            "If you can read it, password reset emails will arrive too. ✅</p>", "text/html")
        try:
            message.send()
        except smtplib.SMTPAuthenticationError as exc:
            raise CommandError(
                f"The mail server refused the username or password ({exc.smtp_code}).\n"
                "  • Gmail / Outlook need an *app password*, not your normal password.\n"
                "    Gmail: turn on 2-Step Verification, then create one at https://myaccount.google.com/apppasswords")
        except smtplib.SMTPSenderRefused as exc:
            raise CommandError(f"The server doesn't allow sending from '{settings.DEFAULT_FROM_EMAIL}' ({exc.smtp_code}).\n"
                               "  • Set from_email to the same address you log in with.")
        except smtplib.SMTPRecipientsRefused:
            raise CommandError(f"The server refused the address '{to}'.")
        except (socket.timeout, TimeoutError):
            raise CommandError(f"No answer from {settings.EMAIL_HOST}:{settings.EMAIL_PORT} within {settings.EMAIL_TIMEOUT} s.\n"
                               "  • Check the host and port (587 with TLS, or 465 with SSL), and that a firewall isn't blocking it.")
        except (socket.gaierror, ConnectionRefusedError, OSError, smtplib.SMTPException) as exc:
            raise CommandError(f"Could not send the email: {exc.__class__.__name__}: {exc}\n"
                               "  • Check host, port and the TLS/SSL setting (587 → use_tls, 465 → use_ssl).")

        if smtp:
            self.stdout.write(self.style.SUCCESS(
                f"Sent! Check the inbox of {to} (and the spam folder) in a minute or two."))
        else:
            self.stdout.write(self.style.SUCCESS("Printed above (no mail server set up)."))
