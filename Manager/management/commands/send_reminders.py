"""Send due task reminders to users' devices.

    python manage.py send_reminders          # check once (e.g. from cron / Task Scheduler every minute)
    python manage.py send_reminders --loop   # keep running and check every 30 seconds
"""
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from Manager.push import push_configured
from Manager.reminder_check import check_and_send_reminders


class Command(BaseCommand):
    help = "Send task reminders whose time has come to the owners' phones and computers."

    def add_arguments(self, parser):
        parser.add_argument("--loop", action="store_true", help="Keep running and check repeatedly.")
        parser.add_argument("--interval", type=int, default=30, help="Seconds between checks with --loop (default 30).")

    def handle(self, *args, loop, interval, **options):
        if not push_configured():
            self.stderr.write(self.style.WARNING(
                "Web Push keys are missing, so reminders can't reach devices. Run: python manage.py generate_vapid_keys"
            ))
        while True:
            close_old_connections()
            processed, delivered = check_and_send_reminders()
            if processed or not loop:
                self.stdout.write(f"{processed} reminder(s) sent to {delivered} device(s).")
            if not loop:
                return
            time.sleep(max(5, interval))
