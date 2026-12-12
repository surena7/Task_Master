"""Find tasks whose reminder time has come and notify the owner.

Run by `python manage.py send_reminders --loop` (or automatically while runserver is
running, see Manager/apps.py).

How a reminder is delivered:
1. A notification to every phone/computer where the user turned reminders on.
2. If no device took it (none set up, or all failed), an email, when the user allows it
   and a mail account is set up.
3. If it still couldn't be delivered because of a temporary problem (no network, push
   service busy), it is tried again every minute for up to 2 hours.
A reminder is never sent twice: each one is "claimed" in the database before sending.
"""
import logging
import threading
from datetime import timedelta

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db.models import Min, Q
from django.urls import reverse
from django.utils import timezone

from Manager.models import Task

from .push import deliver_to_user

logger = logging.getLogger(__name__)

RETRY_EVERY = timedelta(minutes=1)
RETRY_FOR = timedelta(hours=2)

# Set when a reminder is created or changed, so the background loop wakes up right away
# and sends it on time to the second (see Manager/apps.py and Manager/signals.py).
wake_up = threading.Event()


def site_url():
    """The site's address for links in emails."""
    return settings.SITE_URL


def _local(dt, user):
    return timezone.localtime(dt, user.tzinfo)


def reminder_text(task, now=None):
    """The notification body, e.g. 'Due in 30 minutes · ⚡ Urgent & Important' (on the owner's clock)."""
    now = now or timezone.now()
    due = _local(task.due_date, task.user)
    minutes = round((task.due_date - now).total_seconds() / 60)
    if minutes > 2 * 24 * 60:
        when = f"Due {due:%a %b %d, %H:%M}"
    elif minutes >= 120:
        when = f"Due in {minutes // 60} hours (at {due:%H:%M})"
    elif minutes >= 60:
        when = f"Due in 1 hour {minutes - 60} min" if minutes > 60 else "Due in 1 hour"
    elif minutes > 0:
        when = f"Due in {minutes} minute{'s' if minutes != 1 else ''}"
    elif minutes > -2:
        when = "Due now"
    else:
        when = f"Overdue since {due:%b %d, %H:%M}"
    return f"{when} · {task.get_priority_display()}"


def email_reminders_available():
    flag = getattr(settings, "REMINDER_EMAILS", "auto")
    if flag == "auto":
        return settings.EMAIL_BACKEND.endswith("smtp.EmailBackend")
    return bool(flag)


def send_reminder_email(task, now=None):
    """Email the reminder. Returns True if the mail server accepted it."""
    user = task.user
    link = site_url() + reverse("Manager:task_detail", args=[task.pk])
    text = reminder_text(task, now)
    due = _local(task.due_date, user)
    message = EmailMultiAlternatives(
        subject=f"⏰ Reminder: {task.title}",
        body=(f"Hi {user.username},\n\n{task.title}\n{text}\nDue: {due:%A, %b %d, %Y at %H:%M} ({user.tzinfo.key})\n\n"
              f"Open the task: {link}\n\n"
              "You got this email because none of your devices could show the notification. "
              "You can turn reminder emails off on your profile page.\n\n— TaskMaster"),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[user.email],
    )
    message.attach_alternative(
        f"""<div style="font-family:Arial,Helvetica,sans-serif;background:#0b0e1a;padding:24px 12px;">
  <div style="max-width:480px;margin:0 auto;background:#151a2e;border:1px solid #2a3150;border-radius:16px;padding:24px 26px;color:#e8ecff;">
    <div style="font-size:13px;color:#a78bfa;font-weight:bold;letter-spacing:.5px;">⏰ TASKMASTER REMINDER</div>
    <h1 style="font-size:20px;margin:10px 0 6px;color:#fff;">{_esc(task.title)}</h1>
    <p style="margin:0 0 4px;font-size:15px;color:#c3cbe8;">{_esc(text)}</p>
    <p style="margin:0 0 20px;font-size:13px;color:#8b97c2;">Due {due:%A, %b %d, %Y at %H:%M}</p>
    <a href="{link}" style="display:inline-block;background:#7c6df0;color:#fff;text-decoration:none;font-weight:bold;padding:11px 22px;border-radius:999px;">Open the task</a>
    <p style="margin:20px 0 0;font-size:12px;color:#6b7aa3;">You got this email because none of your devices could show the notification.
    You can turn reminder emails off on your profile page.</p>
  </div></div>""", "text/html")
    try:
        message.send()
        return True
    except Exception:
        logger.exception("Could not email the reminder for task %s", task.pk)
        return False


def _esc(value):
    from django.utils.html import escape
    return escape(value)


def deliver_reminder(task, now=None):
    """Try every way to reach the user. Returns (delivered, worth_retrying, how, devices notified)."""
    push = deliver_to_user(
        task.user,
        title=f"⏰ {task.title}",
        body=reminder_text(task, now),
        url=reverse("Manager:task_detail", args=[task.pk]),
        tag=f"task-{task.pk}",
    )
    if push["ok"]:
        return True, False, f"{push['ok']} device(s)", push["ok"]
    if task.user.email_reminders and task.user.email and email_reminders_available():
        if send_reminder_email(task, now):
            return True, False, "email", 0
        return False, True, "email failed", 0
    # Nothing could take it: worth another try only if a device failed for a temporary reason.
    return False, push["failed"] > 0, ("no device available" if not push["failed"] else "devices unreachable"), 0


def due_reminders(now=None):
    now = now or timezone.now()
    return (
        Task.objects.filter(reminder_sent=False, finished=False, reminder_at__isnull=False, reminder_at__lte=now)
        .filter(Q(reminder_next_try__isnull=True) | Q(reminder_next_try__lte=now))
        .select_related("user")
        .filter(user__is_active=True)
        .order_by("reminder_at")
    )


def seconds_until_next_reminder(now=None):
    """How long until the next reminder is due (None if there is none)."""
    now = now or timezone.now()
    pending = Task.objects.filter(reminder_sent=False, finished=False, reminder_at__isnull=False, user__is_active=True)
    first = pending.filter(reminder_next_try__isnull=True).aggregate(t=Min("reminder_at"))["t"]
    retry = pending.filter(reminder_next_try__isnull=False).aggregate(t=Min("reminder_next_try"))["t"]
    times = [t for t in (first, retry) if t is not None]
    if not times:
        return None
    return max(0.0, (min(times) - now).total_seconds())


def check_and_send_reminders(now=None):
    """Send every reminder that is due. Returns (reminders delivered, devices notified)."""
    now = now or timezone.now()
    processed = delivered = 0
    for task in due_reminders(now):
        # Claim it first so two checkers running at once can't both send it.
        claimed = Task.objects.filter(pk=task.pk, reminder_sent=False).update(reminder_sent=True)
        if not claimed:
            continue
        ok, retry, how, devices = deliver_reminder(task, now)
        if ok:
            Task.objects.filter(pk=task.pk).update(reminder_next_try=None)
            processed += 1
            delivered += devices
            logger.info("Reminder for task %s (%s) delivered: %s", task.pk, task.title, how)
        elif retry and now - task.reminder_at < RETRY_FOR:
            Task.objects.filter(pk=task.pk).update(reminder_sent=False, reminder_next_try=now + RETRY_EVERY)
            logger.warning("Reminder for task %s not delivered yet (%s); trying again in a minute", task.pk, how)
        else:
            logger.warning("Reminder for task %s could not be delivered (%s)", task.pk, how)
    return processed, delivered


def run_forever(max_wait=30, stop=None):
    """Keep sending reminders, waking up exactly when the next one is due."""
    from django.db import close_old_connections
    while stop is None or not stop.is_set():
        try:
            close_old_connections()
            check_and_send_reminders()
            wait = seconds_until_next_reminder()
        except Exception:  # never let one bad reminder stop all the others
            logger.exception("Reminder check failed")
            wait = None
        wait = max_wait if wait is None else min(max_wait, max(0.2, wait + 0.05))
        wake_up.wait(timeout=wait)
        wake_up.clear()
