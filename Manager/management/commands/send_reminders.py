"""Send due task reminders to users' devices (or by email when no device can take them).

    python manage.py send_reminders          # check once (e.g. from cron / Task Scheduler every minute)
    python manage.py send_reminders --loop   # keep running; wakes up exactly when the next reminder is due

While `python manage.py runserver` runs, this happens automatically in the background.
"""
from django.core.management.base import BaseCommand
from django.db import close_old_connections

from Manager.push import push_configured
from Manager.reminder_check import check_and_send_reminders, email_reminders_available, run_forever


class Command(BaseCommand):
    help = "Send task reminders whose time has come to the owners' phones and computers (or by email)."

    def add_arguments(self, parser):
        parser.add_argument("--loop", action="store_true", help="Keep running and send each reminder on time.")
        parser.add_argument("--interval", type=int, default=30,
                            help="With --loop: longest time between checks, in seconds (default 30).")

    def handle(self, *args, loop, interval, **options):
        if not push_configured():
            self.stderr.write(self.style.WARNING(
                "Web Push keys are missing, so reminders can't reach devices. Run: python manage.py generate_vapid_keys"))
        if not email_reminders_available():
            self.stderr.write(self.style.WARNING(
                "No mail account is set up, so reminders can't fall back to email (see email_settings.example.json)."))
        if loop:
            self.stdout.write("Sending reminders on time. Press Ctrl+C to stop.")
            run_forever(max_wait=max(5, interval))
            return
        close_old_connections()
        processed, delivered = check_and_send_reminders()
        self.stdout.write(f"{processed} reminder(s) delivered to {delivered} device(s).")
