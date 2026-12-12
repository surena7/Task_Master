"""Signal handlers.

Reminders are sent by Manager/reminder_check.py. When a task with a reminder is saved,
the background checker (running inside runserver) is woken up so it can re-plan and
send the new reminder exactly on time, instead of waiting for its next round.
"""
from django.db.models.signals import post_save
from django.dispatch import receiver

from Manager.models import Task


@receiver(post_save, sender=Task, dispatch_uid="taskmaster-wake-reminders")
def wake_reminder_checker(sender, instance, **kwargs):
    if instance.reminder_at and not instance.reminder_sent:
        from Manager.reminder_check import wake_up
        wake_up.set()
