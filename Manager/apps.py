import os
import sys
import threading
import time

from django.apps import AppConfig


def _reminder_loop(interval):
    """Background loop used while runserver runs (see ManagerConfig.ready).

    Starts with a check (reminders that came due while the server was off go out right
    away), then sleeps exactly until the next reminder is due (at most `interval` seconds).
    """
    from Manager.reminder_check import run_forever

    time.sleep(2)   # let the server finish starting
    while True:
        try:
            run_forever(max_wait=interval)
        except Exception:  # keep the loop alive no matter what
            import logging
            logging.getLogger(__name__).exception("Reminder loop crashed; restarting")
            time.sleep(5)


class ManagerConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'Manager'

    def ready(self):
        import Manager.signals  # noqa: F401

        from django.conf import settings

        # With `manage.py runserver`, check for due reminders in the background so they
        # work without extra setup. Django's auto-reloader runs two processes; only the
        # one that serves requests (RUN_MAIN=true, or --noreload) starts the loop.
        running_server = len(sys.argv) > 1 and sys.argv[1] == "runserver"
        serving_process = os.environ.get("RUN_MAIN") == "true" or "--noreload" in sys.argv
        if getattr(settings, "REMINDERS_AUTORUN", False) and running_server and serving_process:
            interval = getattr(settings, "REMINDER_CHECK_SECONDS", 30)
            threading.Thread(target=_reminder_loop, args=(interval,), daemon=True, name="reminders").start()
