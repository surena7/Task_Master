from datetime import datetime, timedelta, date
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import CustomUser, RecurringTasks, Task


def aware(*args):
    return timezone.make_aware(datetime(*args))


class ScheduleMathTests(TestCase):
    """get_next_occurrence() for each cycle."""

    def setUp(self):
        self.user = CustomUser.objects.create_user(email="math@example.test", password="Xy!12345abc")

    def series(self, **kw):
        return RecurringTasks(user=self.user, title="S", **kw)

    def test_daily_every_n_days(self):
        rec = self.series(repeat_cycle="daily", custom_repeat_cycle=3)
        self.assertEqual(rec.get_next_occurrence(aware(2026, 1, 1, 9)), aware(2026, 1, 4, 9))

    def test_weekly_on_chosen_weekday(self):
        rec = self.series(repeat_cycle="weekly", week_days=5)  # Friday
        # Mon Jan 5 2026 -> Fri Jan 9, then Fri Jan 16
        first = rec.get_next_occurrence(aware(2026, 1, 5, 18))
        self.assertEqual(first, aware(2026, 1, 9, 18))
        self.assertEqual(rec.get_next_occurrence(first), aware(2026, 1, 16, 18))

    def test_weekly_every_two_weeks(self):
        rec = self.series(repeat_cycle="weekly", week_days=1, custom_repeat_cycle=2)
        self.assertEqual(rec.get_next_occurrence(aware(2026, 1, 5, 8)), aware(2026, 1, 19, 8))

    def test_monthly_clamps_to_short_months_and_keeps_the_day(self):
        rec = self.series(repeat_cycle="monthly", month_days=31)
        feb = rec.get_next_occurrence(aware(2026, 1, 31, 10))
        self.assertEqual(feb, aware(2026, 2, 28, 10))
        self.assertEqual(rec.get_next_occurrence(feb), aware(2026, 3, 31, 10))

    def test_monthly_later_day_in_same_month(self):
        rec = self.series(repeat_cycle="monthly", month_days=20)
        self.assertEqual(rec.get_next_occurrence(aware(2026, 4, 10, 10)), aware(2026, 4, 20, 10))

    def test_annually(self):
        rec = self.series(repeat_cycle="annually")
        self.assertEqual(rec.get_next_occurrence(aware(2026, 3, 1, 7)), aware(2027, 3, 1, 7))

    def test_end_of_cycle_stops_the_series(self):
        rec = self.series(repeat_cycle="daily", end_of_the_cycle=date(2026, 1, 2))
        self.assertEqual(rec.get_next_occurrence(aware(2026, 1, 1, 9)), aware(2026, 1, 2, 9))
        self.assertIsNone(rec.get_next_occurrence(aware(2026, 1, 2, 9)))


class RecurringLifecycleTests(TestCase):
    """Complete / delete / come back on schedule."""

    def setUp(self):
        self.user = CustomUser.objects.create_user(email="life@example.test", password="Xy!12345abc")
        self.client.force_login(self.user)
        self.due = timezone.now() + timedelta(hours=2)
        self.task = Task.objects.create(user=self.user, title="Water plants", due_date=self.due)

    def make_recurring(self, **data):
        payload = {"repeat_cycle": "weekly", "custom_repeat_cycle": 1, "is_active": "on"}
        payload.update(data)
        resp = self.client.post(reverse("Manager:recurring_create", args=[self.task.pk]), payload)
        self.assertEqual(resp.status_code, 302)
        self.task.refresh_from_db()
        return self.task.recurring_series

    def test_setting_a_schedule_uses_the_task_as_first_occurrence(self):
        rec = self.make_recurring()
        self.assertEqual(rec.week_days, timezone.localtime(self.due).isoweekday())
        self.assertEqual(rec.next_occurrence, self.due + timedelta(weeks=1))
        self.assertEqual(Task.objects.count(), 1)

    def test_completing_does_not_bring_it_back_instantly(self):
        self.make_recurring()
        self.client.post(reverse("Manager:complete_task", args=[self.task.pk]))
        self.client.get(reverse("Manager:dashboard"))
        self.assertEqual(Task.objects.count(), 1)

    def test_deleted_task_comes_back_on_its_day_once(self):
        rec = self.make_recurring()
        self.client.post(reverse("Manager:complete_task", args=[self.task.pk]))
        self.client.post(reverse("Manager:task_delete", args=[self.task.pk]))
        self.assertFalse(Task.objects.exists())
        rec.refresh_from_db()
        self.assertIsNotNone(rec.next_occurrence)

        # The day before: still nothing.
        self.assertEqual(RecurringTasks.spawn_due(now=rec.next_occurrence - timedelta(days=1)), [])
        # On the scheduled day: it is back, with the same details.
        created = RecurringTasks.spawn_due(now=RecurringTasks.appear_at(rec.next_occurrence))
        self.assertEqual(len(created), 1)
        new = created[0]
        self.assertEqual((new.title, new.due_date, new.recurring_series_id, new.finished),
                         ("Water plants", self.due + timedelta(weeks=1), rec.pk, False))
        # Running again doesn't duplicate it.
        self.assertEqual(RecurringTasks.spawn_due(now=RecurringTasks.appear_at(new.due_date)), [])
        rec.refresh_from_db()
        self.assertEqual(rec.next_occurrence, self.due + timedelta(weeks=2))

    def test_missed_occurrences_only_create_the_latest_one(self):
        rec = self.make_recurring(repeat_cycle="daily")
        created = RecurringTasks.spawn_due(now=self.due + timedelta(days=10))
        self.assertEqual(len(created), 1)
        self.assertEqual(created[0].due_date, self.due + timedelta(days=10))

    def test_dashboard_brings_due_tasks_back(self):
        rec = self.make_recurring(repeat_cycle="daily")
        RecurringTasks.objects.filter(pk=rec.pk).update(next_occurrence=timezone.now() - timedelta(minutes=1))
        resp = self.client.get(reverse("Manager:dashboard"))
        self.assertEqual(Task.objects.filter(recurring_series=rec).count(), 2)
        self.assertContains(resp, "back on schedule")

    def test_deleting_the_schedule_stops_it_but_keeps_tasks(self):
        rec = self.make_recurring(repeat_cycle="daily")
        self.client.post(reverse("Manager:recurring_delete", args=[rec.pk]))
        self.assertFalse(RecurringTasks.objects.exists())
        self.task.refresh_from_db()
        self.assertIsNone(self.task.recurring_series)
        self.assertEqual(RecurringTasks.spawn_due(now=self.due + timedelta(days=5)), [])

    def test_paused_schedule_does_not_spawn(self):
        rec = self.make_recurring(repeat_cycle="daily")
        self.client.post(reverse("Manager:recurring_edit", args=[rec.pk]),
                         {"repeat_cycle": "daily", "custom_repeat_cycle": 1})  # is_active unticked
        self.assertEqual(RecurringTasks.spawn_due(now=self.due + timedelta(days=3)), [])

    def test_changing_the_schedule_recalculates_next_date(self):
        rec = self.make_recurring(repeat_cycle="daily")
        self.client.post(reverse("Manager:recurring_edit", args=[rec.pk]),
                         {"repeat_cycle": "annually", "custom_repeat_cycle": 1, "is_active": "on"})
        rec.refresh_from_db()
        self.assertEqual(timezone.localtime(rec.next_occurrence).year, timezone.localtime(self.due).year + 1)

    def test_editing_the_latest_task_updates_future_occurrences(self):
        rec = self.make_recurring(repeat_cycle="daily")
        self.task.title = "Water all plants"
        self.task.save()
        from .views import sync_series_from_task
        sync_series_from_task(self.task)
        rec.refresh_from_db()
        self.assertEqual(rec.title, "Water all plants")

    def test_task_already_recurring_redirects_to_edit(self):
        rec = self.make_recurring()
        resp = self.client.get(reverse("Manager:recurring_create", args=[self.task.pk]))
        self.assertRedirects(resp, reverse("Manager:recurring_edit", args=[rec.pk]))

    def test_other_users_cannot_touch_a_schedule(self):
        rec = self.make_recurring()
        other = CustomUser.objects.create_user(email="other@example.test", password="Xy!12345abc")
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse("Manager:recurring_edit", args=[rec.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("Manager:recurring_delete", args=[rec.pk])).status_code, 404)

    def test_management_command(self):
        rec = self.make_recurring(repeat_cycle="daily")
        RecurringTasks.objects.filter(pk=rec.pk).update(next_occurrence=timezone.now() - timedelta(minutes=1))
        out = StringIO()
        call_command("spawn_recurring_tasks", stdout=out)
        self.assertIn("1 recurring task(s) created", out.getvalue())
