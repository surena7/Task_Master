"""Find tasks whose reminder time has come and notify the owner's devices.

Run by `python manage.py send_reminders` (or automatically while runserver is
running, see Manager/apps.py).
"""
import logging

from django.urls import reverse
from django.utils import timezone

from Manager.models import Task

from .push import send_to_user

logger = logging.getLogger(__name__)


def reminder_text(task, now=None):
    """The notification body, e.g. 'Due in 30 minutes · ⚡ Urgent & Important'."""
    now = now or timezone.now()
    minutes = round((task.due_date - now).total_seconds() / 60)
    if minutes > 2 * 24 * 60:
        when = f"Due {timezone.localtime(task.due_date):%a %b %d, %H:%M}"
    elif minutes >= 120:
        when = f"Due in {minutes // 60} hours (at {timezone.localtime(task.due_date):%H:%M})"
    elif minutes >= 60:
        when = f"Due in 1 hour {minutes - 60} min" if minutes > 60 else "Due in 1 hour"
    elif minutes > 0:
        when = f"Due in {minutes} minute{'s' if minutes != 1 else ''}"
    elif minutes > -2:
        when = "Due now"
    else:
        when = f"Overdue since {timezone.localtime(task.due_date):%b %d, %H:%M}"
    return f"{when} · {task.get_priority_display()}"


def send_reminder_to_user(task, now=None):
    """Notify the task's owner. Returns how many devices got it."""
    return send_to_user(
        task.user,
        title=f"⏰ {task.title}",
        body=reminder_text(task, now),
        url=reverse("Manager:task_detail", args=[task.pk]),
        tag=f"task-{task.pk}",
    )


def due_reminders(now=None):
    now = now or timezone.now()
    return (
        Task.objects.filter(reminder_sent=False, finished=False, reminder_at__isnull=False, reminder_at__lte=now)
        .select_related("user")
        .filter(user__is_active=True)
    )


def check_and_send_reminders(now=None):
    """Send every reminder that is due. Returns (reminders processed, devices notified)."""
    now = now or timezone.now()
    processed = delivered = 0
    for task in due_reminders(now):
        # Mark it first so a slow push service can't cause a duplicate on the next run.
        updated = Task.objects.filter(pk=task.pk, reminder_sent=False).update(reminder_sent=True)
        if not updated:
            continue
        devices = send_reminder_to_user(task, now)
        processed += 1
        delivered += devices
        logger.info("Reminder for task %s (%s) sent to %s device(s)", task.pk, task.title, devices)
    return processed, delivered
