
from django.db import migrations
from datetime import timedelta
from dateutil.relativedelta import relativedelta


def _next_occurrence(rec, base_date):
    if base_date is None:
        return None
    if rec.end_of_the_cycle and base_date.date() >= rec.end_of_the_cycle:
        return None
    if rec.repeat_cycle == "daily":
        return base_date + timedelta(days=rec.custom_repeat_cycle or 1)
    if rec.repeat_cycle == "weekly":
        nxt = base_date + timedelta(weeks=1)
        if rec.week_days:
            while nxt.isoweekday() != rec.week_days:
                nxt += timedelta(days=1)
        return nxt
    if rec.repeat_cycle == "monthly":
        nxt = base_date + relativedelta(months=1)
        if rec.month_days:
            try:
                nxt = nxt.replace(day=rec.month_days)
            except ValueError:
                pass
        return nxt
    if rec.repeat_cycle == "annually":
        return base_date + relativedelta(years=1)
    return None


def forwards(apps, schema_editor):
    RecurringTasks = apps.get_model("Manager", "RecurringTasks")
    for rec in RecurringTasks.objects.select_related("task").all():
        task = rec.task
        if not task:
            continue

        # Fill the snapshot from the task
        rec.user_id = task.user_id
        rec.title = task.title
        rec.description = task.description or ""
        rec.priority = task.priority
        rec.estimated_minutes = task.estimated_minutes
        rec.reminder_enabled = task.reminder_enabled
        rec.reminder_type = task.reminder_type
        rec.next_occurrence = _next_occurrence(rec, task.due_date)
        rec.save()

        # Copy the tags onto the new M2M field
        tag_ids = list(task.tags.values_list("id", flat=True))
        if tag_ids:
            rec.tags.set(tag_ids)


def backwards(apps, schema_editor):
    # When this migration is reversed we don't delete anything,
    # because the columns were added in the previous (schema) migration and are rolled back there
    pass


class Migration(migrations.Migration):

    dependencies = [
        # The previous (schema) migration
        ("Manager", "0001_recurring_decouple_schema"),
        # If a swappable user dependency is needed (usually not, since it uses the auth migrations):
        # migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RunPython(forwards, backwards),
    ]
