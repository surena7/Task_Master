from django.core.management.base import BaseCommand

from Manager.models import RecurringTasks


class Command(BaseCommand):
    help = "Create the recurring tasks whose scheduled day has arrived (safe to run as often as you like)."

    def handle(self, *args, **options):
        created = RecurringTasks.spawn_due()
        for task in created:
            self.stdout.write(f"Created '{task.title}' for {task.user} (due {task.due_date:%Y-%m-%d %H:%M})")
        self.stdout.write(self.style.SUCCESS(f"{len(created)} recurring task(s) created."))
