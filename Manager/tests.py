import json
from datetime import datetime, timedelta, date
from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import AdminAction, Announcement, CustomUser, Goal, RecurringTasks, Tag, Task

# Tests create many users; a fast hasher keeps the suite quick (tests only).
FAST_HASHER = override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])


def aware(*args):
    return timezone.make_aware(datetime(*args))


@FAST_HASHER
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


@FAST_HASHER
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


@FAST_HASHER
class LeaderBoardTests(TestCase):
    """The user's own place is shown under the top 10 and matches the list order."""

    def setUp(self):
        self.url = reverse("Manager:leader-board")

    def make_users(self, scores):
        return [CustomUser.objects.create_user(email=f"p{i}@example.test", password="Xy!12345abc", scores=s)
                for i, s in enumerate(scores)]

    def test_user_outside_top_ten_sees_own_rank(self):
        self.make_users([200 - i * 10 for i in range(12)])  # 200 ... 90
        me = CustomUser.objects.create_user(email="me@example.test", password="Xy!12345abc", scores=95)
        self.client.force_login(me)
        resp = self.client.get(self.url)
        self.assertFalse(resp.context["is_top_ten"])
        self.assertEqual(resp.context["user_rank"], 12)  # 11 users have more than 95
        self.assertEqual(resp.context["points_to_top_ten"], 16)  # #10 has 110
        self.assertContains(resp, "#12 of 13 players")

    def test_ties_use_the_same_order_as_the_list(self):
        self.make_users([0] * 12)
        me = CustomUser.objects.create_user(email="me@example.test", password="Xy!12345abc", scores=0)
        self.client.force_login(me)
        resp = self.client.get(self.url)
        # Everyone has 0 points; I joined last, so I'm 13th, not 1st.
        self.assertEqual(resp.context["user_rank"], 13)
        self.assertFalse(resp.context["is_top_ten"])

    def test_rank_matches_position_for_everyone(self):
        users = self.make_users([50, 50, 30, 30, 30, 10] + [0] * 8)
        ordered = list(CustomUser.objects.order_by("-scores", "date_joined", "id"))
        for user in users:
            self.client.force_login(user)
            resp = self.client.get(self.url)
            self.assertEqual(resp.context["user_rank"], ordered.index(user) + 1)

    def test_user_in_top_ten_has_no_extra_row(self):
        users = self.make_users([100, 50, 10])
        self.client.force_login(users[1])
        resp = self.client.get(self.url)
        self.assertTrue(resp.context["is_top_ten"])
        self.assertEqual(resp.context["user_rank"], 2)
        self.assertNotContains(resp, "players ·")
        self.assertNotContains(resp, "of 3 players")


@FAST_HASHER
class AdminLeaderBoardTests(TestCase):
    """Superuser-only admin leaderboard and user detail pages."""

    def setUp(self):
        self.admin = CustomUser.objects.create_superuser(email="boss@example.test", password="Xy!12345abc")
        self.list_url = reverse("Manager:admin_leaderboard")

    def make_users(self, n, **extra):
        return [CustomUser.objects.create_user(email=f"u{i}@example.test", password="Xy!12345abc",
                                               scores=(n - i) * 10, **extra) for i in range(n)]

    def test_only_superusers_can_open_the_pages(self):
        normal = self.make_users(1)[0]
        detail_url = reverse("Manager:admin_user_detail", args=[normal.pk])
        # Logged out -> login page
        self.assertRedirects(self.client.get(self.list_url), f"{reverse('Manager:login')}?next={self.list_url}")
        # Normal user -> 403
        self.client.force_login(normal)
        self.assertEqual(self.client.get(self.list_url).status_code, 403)
        self.assertEqual(self.client.get(detail_url).status_code, 403)
        # Superuser -> OK
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(self.list_url).status_code, 200)
        self.assertEqual(self.client.get(detail_url).status_code, 200)

    def test_dashboard_link_only_for_superusers(self):
        normal = self.make_users(1)[0]
        self.client.force_login(normal)
        self.assertNotContains(self.client.get(reverse("Manager:dashboard")), self.list_url)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse("Manager:dashboard")), self.list_url)

    def test_lists_every_user_with_leaderboard_rank(self):
        users = self.make_users(30)  # more than one page
        inactive = users[0]
        inactive.is_active = False
        inactive.save()
        self.client.force_login(self.admin)
        resp = self.client.get(self.list_url)
        self.assertEqual(resp.context["paginator"].count, 31)  # 30 + the admin, inactive included
        page = list(resp.context["users"])
        self.assertEqual(len(page), 25)
        # Ranks follow the public leaderboard order and skip inactive users.
        self.assertEqual([u.rank for u in page[:3]], [1, 2, 3])
        self.assertEqual(page[0], users[1])
        resp2 = self.client.get(self.list_url, {"page": 2})
        self.assertIsNone(list(resp2.context["users"])[-1].rank)  # inactive user sorted last, unranked

    def test_search_filter_and_sort(self):
        self.make_users(5)
        Task.objects.create(user=self.admin, title="Late", due_date=timezone.now() - timedelta(days=1))
        self.client.force_login(self.admin)

        resp = self.client.get(self.list_url, {"q": "u3@"})
        self.assertEqual([u.email for u in resp.context["users"]], ["u3@example.test"])

        resp = self.client.get(self.list_url, {"status": "admins"})
        self.assertEqual([u.email for u in resp.context["users"]], ["boss@example.test"])

        resp = self.client.get(self.list_url, {"sort": "overdue"})
        first = resp.context["users"][0]
        self.assertEqual((first.email, first.overdue_count, first.task_count), ("boss@example.test", 1, 1))

        # Unknown values fall back to defaults instead of erroring.
        self.assertEqual(self.client.get(self.list_url, {"sort": "x", "status": "y"}).status_code, 200)

    def test_pagination_keeps_filters(self):
        self.make_users(30)
        self.client.force_login(self.admin)
        resp = self.client.get(self.list_url, {"status": "active", "sort": "name"})
        self.assertContains(resp, "status=active&amp;sort=name&amp;page=2")

    def test_user_detail_shows_activity(self):
        member = self.make_users(3)[1]
        Task.objects.create(user=member, title="Write report", due_date=timezone.now() + timedelta(days=1))
        Goal.objects.create(user=member, title="Learn Django", progress_percentage=40)
        self.client.force_login(self.admin)
        resp = self.client.get(reverse("Manager:admin_user_detail", args=[member.pk]))
        self.assertEqual(resp.context["rank"], 2)
        self.assertContains(resp, "Write report")
        self.assertContains(resp, "Learn Django")
        self.assertContains(resp, member.email)


@FAST_HASHER
class ControlPanelTests(TestCase):
    """Superuser control panel: ban, roles, points, delete, announcements, log."""

    PASSWORD = "Xy!12345abc"

    def setUp(self):
        self.admin = CustomUser.objects.create_superuser(email="boss@example.test", password=self.PASSWORD)
        self.member = CustomUser.objects.create_user(email="member@example.test", password=self.PASSWORD, scores=40)
        self.client.force_login(self.admin)

    def act(self, user, action, **data):
        return self.client.post(reverse("Manager:admin_user_action", args=[user.pk, action]), data)

    def test_pages_and_actions_are_superuser_only(self):
        other = CustomUser.objects.create_user(email="other@example.test", password=self.PASSWORD)
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse("Manager:control_panel")).status_code, 403)
        self.assertEqual(self.client.get(reverse("Manager:admin_log")).status_code, 403)
        self.assertEqual(self.act(self.member, "ban").status_code, 403)
        self.member.refresh_from_db()
        self.assertTrue(self.member.is_active)

    def test_actions_need_post(self):
        url = reverse("Manager:admin_user_action", args=[self.member.pk, "ban"])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertEqual(self.act(self.member, "nonsense").status_code, 404)

    def test_pages_load(self):
        for name in ["control_panel", "admin_log", "dashboard"]:
            self.assertEqual(self.client.get(reverse(f"Manager:{name}")).status_code, 200, name)
        self.assertContains(self.client.get(reverse("Manager:dashboard")), reverse("Manager:control_panel"))
        self.assertEqual(self.client.get(reverse("Manager:admin_user_detail", args=[self.member.pk])).status_code, 200)

    def test_ban_logs_out_blocks_login_and_shows_reason(self):
        member_client = self.client_class()
        member_client.force_login(self.member)
        self.act(self.member, "ban", reason="Spamming")
        self.member.refresh_from_db()
        self.assertFalse(self.member.is_active)
        self.assertTrue(self.member.is_banned)
        self.assertEqual(self.member.ban_reason, "Spamming")
        # Their existing session is gone.
        self.assertEqual(member_client.get(reverse("Manager:dashboard")).status_code, 302)
        # Login shows the reason, but only with the right password.
        resp = self.client_class().post(reverse("Manager:login"), {"username": "member@example.test", "password": self.PASSWORD})
        self.assertContains(resp, "suspended")
        self.assertContains(resp, "Spamming")
        resp = self.client_class().post(reverse("Manager:login"), {"username": "member@example.test", "password": "wrong"})
        self.assertNotContains(resp, "suspended")
        self.assertContains(resp, "Invalid email or password.")
        self.assertTrue(AdminAction.objects.filter(action="ban", target=self.member, details="Spamming").exists())

    def test_unban(self):
        self.act(self.member, "ban")
        self.act(self.member, "unban")
        self.member.refresh_from_db()
        self.assertTrue(self.member.is_active)
        self.assertIsNone(self.member.banned_at)
        resp = self.client_class().post(reverse("Manager:login"), {"username": "member@example.test", "password": self.PASSWORD})
        self.assertRedirects(resp, reverse("Manager:dashboard"), fetch_redirect_response=False)

    def test_change_role(self):
        self.act(self.member, "role", role="staff")
        self.member.refresh_from_db()
        self.assertEqual((self.member.is_staff, self.member.is_superuser), (True, False))
        self.act(self.member, "role", role="superuser")
        self.member.refresh_from_db()
        self.assertEqual((self.member.is_staff, self.member.is_superuser), (True, True))
        self.act(self.member, "role", role="member")
        self.member.refresh_from_db()
        self.assertEqual((self.member.is_staff, self.member.is_superuser), (False, False))
        self.assertEqual(AdminAction.objects.filter(action="role").count(), 3)

    def test_points_add_remove_reset(self):
        self.act(self.member, "score", operation="add", amount=25, reason="Bug report")
        self.member.refresh_from_db()
        self.assertEqual(self.member.scores, 65)
        self.act(self.member, "score", operation="remove", amount=100)  # never below 0
        self.member.refresh_from_db()
        self.assertEqual(self.member.scores, 0)
        self.act(self.member, "score", operation="add", amount=10)
        self.act(self.member, "score", operation="reset")
        self.member.refresh_from_db()
        self.assertEqual(self.member.scores, 0)
        log = AdminAction.objects.filter(target=self.member).order_by("created_at", "id")
        self.assertEqual(log[0].details, "40 → 65 (+25) · Bug report")
        self.assertEqual(log[1].details, "65 → 0 (-65)")
        # A missing amount is rejected.
        self.act(self.member, "score", operation="add")
        self.member.refresh_from_db()
        self.assertEqual(self.member.scores, 0)

    def test_allow_username_change(self):
        self.member.can_change_username = False
        self.member.save()
        self.act(self.member, "username")
        self.member.refresh_from_db()
        self.assertTrue(self.member.can_change_username)

    def test_delete_needs_matching_email(self):
        Task.objects.create(user=self.member, title="T", due_date=timezone.now())
        self.act(self.member, "delete", confirm_email="wrong@example.test")
        self.assertTrue(CustomUser.objects.filter(pk=self.member.pk).exists())
        resp = self.act(self.member, "delete", confirm_email="MEMBER@example.test")
        self.assertRedirects(resp, reverse("Manager:admin_leaderboard"))
        self.assertFalse(CustomUser.objects.filter(pk=self.member.pk).exists())
        self.assertFalse(Task.objects.exists())
        entry = AdminAction.objects.get(action="delete")
        self.assertIsNone(entry.target)
        self.assertEqual(entry.target_label, "member@example.test")

    def test_cannot_lock_yourself_out(self):
        for action, data in [("ban", {}), ("role", {"role": "member"}), ("delete", {"confirm_email": self.admin.email})]:
            self.act(self.admin, action, **data)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active and self.admin.is_superuser)
        self.assertFalse(AdminAction.objects.exists())

    def test_last_superuser_is_protected(self):
        from .control_panel import is_last_superuser
        other = CustomUser.objects.create_superuser(email="boss2@example.test", password=self.PASSWORD)
        self.assertFalse(is_last_superuser(other))
        self.act(other, "ban")  # allowed: boss is still an active superuser
        other.refresh_from_db()
        self.assertFalse(other.is_active)
        self.assertTrue(is_last_superuser(self.admin))

    def test_announcements(self):
        self.client.post(reverse("Manager:announcement_create"), {"message": "Maintenance tonight", "level": "warning"})
        ann = Announcement.objects.get()
        member_client = self.client_class()
        member_client.force_login(self.member)
        self.assertContains(member_client.get(reverse("Manager:dashboard")), "Maintenance tonight")
        self.client.post(reverse("Manager:announcement_toggle", args=[ann.pk]))
        self.assertNotContains(member_client.get(reverse("Manager:dashboard")), "Maintenance tonight")
        self.client.post(reverse("Manager:announcement_delete", args=[ann.pk]))
        self.assertFalse(Announcement.objects.exists())
        self.assertEqual(AdminAction.objects.filter(action="announce").count(), 3)

    def test_log_page_filters(self):
        self.act(self.member, "score", operation="add", amount=5)
        self.act(self.member, "ban")
        resp = self.client.get(reverse("Manager:admin_log"), {"action": "ban"})
        self.assertEqual([a.action for a in resp.context["actions"]], ["ban"])


@FAST_HASHER
class AdminPasswordChangeTests(TestCase):
    """Superusers can set another user's password from the control panel."""

    OLD = "Xy!12345abc"
    NEW = "NewPass!789xyz"

    def setUp(self):
        self.admin = CustomUser.objects.create_superuser(email="boss@example.test", password=self.OLD)
        self.member = CustomUser.objects.create_user(email="member@example.test", password=self.OLD)
        self.client.force_login(self.admin)

    def set_password(self, user, p1, p2=None):
        data = {"new_password1": p1, "new_password2": p2 or p1}
        return self.client.post(reverse("Manager:admin_user_action", args=[user.pk, "password"]), data)

    def test_changes_password_and_logs_out_everywhere(self):
        member_client = self.client_class()
        member_client.force_login(self.member)
        self.set_password(self.member, self.NEW)
        self.member.refresh_from_db()
        self.assertTrue(self.member.check_password(self.NEW))
        self.assertFalse(self.member.check_password(self.OLD))
        self.assertEqual(member_client.get(reverse("Manager:dashboard")).status_code, 302)
        entry = AdminAction.objects.get(action="password")
        self.assertEqual(entry.target, self.member)
        self.assertNotIn(self.NEW, entry.details)  # the password is never logged

    def test_rejects_mismatch_and_weak_passwords(self):
        self.set_password(self.member, self.NEW, "Different!789xyz")
        self.set_password(self.member, "weak")
        self.member.refresh_from_db()
        self.assertTrue(self.member.check_password(self.OLD))
        self.assertFalse(AdminAction.objects.filter(action="password").exists())

    def test_changing_own_password_keeps_admin_logged_in(self):
        self.set_password(self.admin, self.NEW)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.check_password(self.NEW))
        self.assertEqual(self.client.get(reverse("Manager:control_panel")).status_code, 200)

    def test_only_superusers(self):
        self.client.force_login(self.member)
        other = CustomUser.objects.create_user(email="other@example.test", password=self.OLD)
        self.assertEqual(self.set_password(other, self.NEW).status_code, 403)
        other.refresh_from_db()
        self.assertTrue(other.check_password(self.OLD))

    def test_new_password_works_at_login(self):
        self.set_password(self.member, self.NEW)
        resp = self.client_class().post(reverse("Manager:login"), {"username": "member@example.test", "password": self.NEW})
        self.assertRedirects(resp, reverse("Manager:dashboard"), fetch_redirect_response=False)


@FAST_HASHER
class ProfileTests(TestCase):
    """The user's own profile page: info, stats and self-service editing."""

    PASSWORD = "Xy!12345abc"

    def setUp(self):
        self.user = CustomUser.objects.create_user(email="me@example.test", password=self.PASSWORD, scores=30)
        self.other = CustomUser.objects.create_user(email="taken@example.test", password=self.PASSWORD, scores=50)
        self.url = reverse("Manager:profile")
        self.client.force_login(self.user)

    def post(self, form, **data):
        return self.client.post(self.url, {"form": form, **data})

    def test_login_required(self):
        self.client.logout()
        self.assertRedirects(self.client.get(self.url), f"{reverse('Manager:login')}?next={self.url}")

    def test_shows_info_and_stats(self):
        Task.objects.create(user=self.user, title="Late one", due_date=timezone.now() - timedelta(days=1))
        Task.objects.create(user=self.user, title="Finished one", due_date=timezone.now(), finished=True)
        resp = self.client.get(self.url)
        self.assertContains(resp, "me@example.test")
        self.assertEqual(resp.context["place"], 2)  # "taken" has more points
        self.assertEqual(resp.context["ranked_users"], 2)
        self.assertEqual((resp.context["pending_count"], resp.context["overdue_count"]), (1, 1))
        self.assertContains(resp, "Finished one")

    def test_every_avatar_links_to_profile(self):
        for name in ["dashboard", "goallist", "goal_create", "profile"]:
            self.assertContains(self.client.get(reverse(f"Manager:{name}")), f'href="{self.url}"', msg_prefix=name)
        self.assertRedirects(self.client.get(reverse("Manager:change_username")), self.url)

    def test_change_name(self):
        self.post("details", first_name="  Ada ", last_name="Lovelace")
        self.user.refresh_from_db()
        self.assertEqual(self.user.get_full_name(), "Ada Lovelace")

    def test_change_username_once(self):
        resp = self.post("username", username="ada_l")
        self.assertRedirects(resp, f"{self.url}?section=username")
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, "ada_l")
        self.assertFalse(self.user.can_change_username)
        # Second change is refused.
        resp = self.post("username", username="ada_two")
        self.assertContains(resp, "already used your one username change")
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, "ada_l")

    def test_username_rules(self):
        cases = {
            "ab": "at least 3",
            "has space": "No spaces",
            "TAKEN": "already taken",  # case-insensitive clash with "taken"
            "x" * 31: "at most 30",
        }
        for bad, message in cases.items():
            resp = self.post("username", username=bad)
            self.assertContains(resp, message, msg_prefix=bad)
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, "me")
        self.assertTrue(self.user.can_change_username)

    def test_change_email_needs_password(self):
        resp = self.post("email", email="new@example.test", current_password="wrong")
        self.assertContains(resp, "current password is not correct")
        resp = self.post("email", email="TAKEN@example.test", current_password=self.PASSWORD)
        self.assertContains(resp, "already registered")
        self.post("email", email="new@example.test", current_password=self.PASSWORD)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "new@example.test")
        login = self.client_class().post(reverse("Manager:login"), {"username": "new@example.test", "password": self.PASSWORD})
        self.assertEqual(login.status_code, 302)

    def test_change_password_keeps_you_logged_in(self):
        new = "Brand!New123x"
        other_device = self.client_class()
        other_device.force_login(self.user)
        resp = self.post("password", old_password="wrong", new_password1=new, new_password2=new)
        self.assertContains(resp, "old password was entered incorrectly")
        self.post("password", old_password=self.PASSWORD, new_password1=new, new_password2=new)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(new))
        self.assertEqual(self.client.get(self.url).status_code, 200)           # still logged in here
        self.assertEqual(other_device.get(self.url).status_code, 302)          # other device logged out

    def test_weak_password_rejected(self):
        self.post("password", old_password=self.PASSWORD, new_password1="weak", new_password2="weak")
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.PASSWORD))

    def test_delete_account(self):
        Task.objects.create(user=self.user, title="Mine", due_date=timezone.now())
        resp = self.post("delete", password="wrong")
        self.assertContains(resp, "account was not deleted")
        resp = self.post("delete", password=self.PASSWORD)
        self.assertRedirects(resp, reverse("web:home"), fetch_redirect_response=False)
        self.assertFalse(CustomUser.objects.filter(email="me@example.test").exists())
        self.assertFalse(Task.objects.filter(title="Mine").exists())

    def test_last_superuser_cannot_delete_self(self):
        boss = CustomUser.objects.create_superuser(email="boss@example.test", password=self.PASSWORD)
        self.client.force_login(boss)
        self.assertContains(self.client.get(self.url), "only superuser")
        self.post("delete", password=self.PASSWORD)
        self.assertTrue(CustomUser.objects.filter(pk=boss.pk).exists())

    def test_unknown_form_is_ignored(self):
        self.assertRedirects(self.post("hack", username="x"), self.url)


@FAST_HASHER
class DailyStreakTests(TestCase):
    """Consecutive days with a completed task, and the flame that shows it."""

    def setUp(self):
        self.user = CustomUser.objects.create_user(email="streak@example.test", password="Xy!12345abc")
        self.today = timezone.localdate()

    def day(self, offset):
        return self.today + timedelta(days=offset)

    def test_consecutive_days_grow_the_streak(self):
        for offset in (-2, -1, 0):
            self.assertTrue(self.user.record_streak_day(self.day(offset)))
        self.assertEqual((self.user.current_streak, self.user.longest_streak, self.user.streak), (3, 3, 3))
        self.assertFalse(self.user.streak_at_risk)

    def test_same_day_counts_once(self):
        self.user.record_streak_day(self.today)
        self.assertFalse(self.user.record_streak_day(self.today))
        self.assertEqual(self.user.current_streak, 1)

    def test_streak_survives_until_end_of_next_day_then_breaks(self):
        self.user.record_streak_day(self.day(-1))
        self.assertEqual(self.user.streak, 1)
        self.assertTrue(self.user.streak_at_risk)       # nothing done today yet
        self.user.last_streak_date = self.day(-2)
        self.assertEqual(self.user.streak, 0)            # a whole day was missed

    def test_missed_day_restarts_but_keeps_best(self):
        for offset in (-6, -5, -4, -3):
            self.user.record_streak_day(self.day(offset))
        self.user.record_streak_day(self.today)          # day -2 and -1 were missed
        self.assertEqual((self.user.current_streak, self.user.longest_streak), (1, 4))

    def test_completing_tasks_updates_streak_once_per_day(self):
        self.client.force_login(self.user)
        self.user.record_streak_day(self.day(-1))
        tasks = [Task.objects.create(user=self.user, title=f"T{i}", due_date=timezone.now()) for i in range(2)]
        resp = self.client.post(reverse("Manager:complete_task", args=[tasks[0].pk]), follow=True)
        self.assertContains(resp, "2-day streak")
        self.client.post(reverse("Manager:complete_task", args=[tasks[1].pk]))
        self.user.refresh_from_db()
        self.assertEqual((self.user.current_streak, self.user.last_streak_date), (2, self.today))

    def test_flame_stages(self):
        from .templatetags.streak_tags import flame_stage, flame_stage_name, streak_next_stage
        expected = {0: 0, 1: 1, 2: 1, 3: 2, 6: 2, 7: 3, 13: 3, 14: 4, 29: 4, 30: 5, 99: 5, 100: 6, 365: 6}
        for days, stage in expected.items():
            self.assertEqual(flame_stage(days), stage, days)
        self.assertEqual(flame_stage_name(7), "Blaze")
        self.assertEqual(streak_next_stage(5), "2 more days to Blaze")
        self.assertEqual(streak_next_stage(13), "1 more day to Blue-hot")
        self.assertEqual(streak_next_stage(150), "")

    def test_flame_shape_changes_with_stage(self):
        from django.template import Context, Template
        tpl = Template("{% load streak_tags %}{% streak_flame days size='md' %}")
        small, big = tpl.render(Context({"days": 1})), tpl.render(Context({"days": 30}))
        self.assertIn("streak-stage-1", small)
        self.assertIn("streak-stage-5", big)
        self.assertNotIn("flame-sparks", small)
        self.assertIn("flame-sparks", big)
        self.assertNotEqual(small.split('d="')[1].split('"')[0], big.split('d="')[1].split('"')[0])

    def test_flame_shows_on_dashboard_profile_and_leaderboard(self):
        self.user.record_streak_day(self.today)
        other = CustomUser.objects.create_user(email="friend@example.test", password="Xy!12345abc", scores=10,
                                               current_streak=8, last_streak_date=self.today)
        self.client.force_login(self.user)
        for name in ["dashboard", "profile", "leader-board"]:
            resp = self.client.get(reverse(f"Manager:{name}"))
            self.assertContains(resp, "streak-flame", msg_prefix=name)
            self.assertContains(resp, "streak.css", msg_prefix=name)
        board = self.client.get(reverse("Manager:leader-board"))
        self.assertContains(board, "8-day streak · Blaze")  # other people's streaks are visible

    def test_backfill_from_completed_tasks(self):
        import importlib
        backfill = importlib.import_module("Manager.migrations.0008_daily_streak").backfill_streaks
        from django.apps import apps as real_apps
        now = timezone.now()
        for days_ago in (0, 1, 2, 5, 6):  # runs of 3 (current) and 2
            Task.objects.create(user=self.user, title="x", due_date=now, finished=True,
                                completed_at=now - timedelta(days=days_ago))
        CustomUser.objects.filter(pk=self.user.pk).update(current_streak=0, longest_streak=0, last_streak_date=None)
        backfill(real_apps, None)
        self.user.refresh_from_db()
        self.assertEqual((self.user.current_streak, self.user.longest_streak, self.user.streak), (3, 3, 3))


@FAST_HASHER
class PlayerProfileTests(TestCase):
    """Public profiles of top-10 players, opened from the leaderboard."""

    def setUp(self):
        # 12 players with 120, 110, ... 10 points; "me" has 5 points (not in the top 10).
        self.players = [CustomUser.objects.create_user(email=f"p{i}@example.test", password="Xy!12345abc",
                                                       scores=120 - i * 10) for i in range(12)]
        self.me = CustomUser.objects.create_user(email="me@example.test", password="Xy!12345abc", scores=5)
        self.client.force_login(self.me)

    def url(self, user):
        return reverse("Manager:player_profile", args=[user.pk])

    def test_leaderboard_names_link_to_profiles(self):
        resp = self.client.get(reverse("Manager:leader-board"))
        for player in self.players[:10]:
            self.assertContains(resp, f'href="{self.url(player)}"')
        self.assertNotContains(resp, f'href="{self.url(self.players[10])}"')  # #11 isn't shown
        self.assertContains(resp, f'href="{reverse("Manager:profile")}"')    # my own row

    def test_top_player_profile_shows_public_info_only(self):
        top = self.players[0]
        Goal.objects.create(user=top, title="Secret goal title", status="completed")
        Task.objects.create(user=top, title="Secret task title", due_date=timezone.now())
        resp = self.client.get(self.url(top))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, top.username)
        self.assertContains(resp, "#1 of 13")
        self.assertEqual(resp.context["goals_completed"], 1)
        self.assertContains(resp, "115 points")  # 120 - 5: how far ahead of me they are
        for private in (top.email, "Secret goal title", "Secret task title"):
            self.assertNotContains(resp, private)

    def test_players_outside_top_ten_are_private(self):
        resp = self.client.get(self.url(self.players[10]))
        self.assertEqual(resp.status_code, 404)
        self.assertContains(resp, "Profile not available", status_code=404)

    def test_inactive_and_missing_users(self):
        banned = self.players[0]
        banned.is_active = False
        banned.save()
        self.assertEqual(self.client.get(self.url(banned)).status_code, 404)
        self.assertEqual(self.client.get(reverse("Manager:player_profile", args=[99999])).status_code, 404)

    def test_own_profile_redirects(self):
        self.client.force_login(self.players[0])
        self.assertRedirects(self.client.get(self.url(self.players[0])), reverse("Manager:profile"))

    def test_superusers_can_view_anyone(self):
        boss = CustomUser.objects.create_superuser(email="boss@example.test", password="Xy!12345abc")
        self.client.force_login(boss)
        self.assertEqual(self.client.get(self.url(self.players[11])).status_code, 200)

    def test_login_required(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.url(self.players[0])).status_code, 302)


from unittest import mock  # noqa: E402

PUSH_KEYS = override_settings(VAPID_PUBLIC_KEY="test-public", VAPID_PRIVATE_KEY="test-private", VAPID_ADMIN_EMAIL="ops@example.test")


def fake_sub(user, n=1, ua="Mozilla/5.0 (Linux; Android 14) Chrome/130.0 Mobile"):
    from .models import PushSubscription
    return PushSubscription.objects.create(
        user=user, endpoint=f"https://push.example.test/{user.pk}/{n}", p256dh="p", auth="a", user_agent=ua)


@FAST_HASHER
@PUSH_KEYS
class ReminderTimeTests(TestCase):
    """reminder_at is worked out from the reminder choice and re-armed when it changes."""

    def setUp(self):
        self.user = CustomUser.objects.create_user(email="r@example.test", password="Xy!12345abc")
        self.due = timezone.now() + timedelta(days=2)

    def make(self, **kw):
        return Task.objects.create(user=self.user, title="Dentist", due_date=self.due, **kw)

    def test_reminder_times(self):
        self.assertIsNone(self.make().reminder_at)
        self.assertEqual(self.make(reminder_enabled=True, reminder_type="on_time").reminder_at, self.due)
        t = self.make(reminder_enabled=True, reminder_type="before", reminder_offset_minutes=30)
        self.assertEqual(t.reminder_at, self.due - timedelta(minutes=30))
        at = self.due - timedelta(hours=5)
        self.assertEqual(self.make(reminder_enabled=True, reminder_type="custom", reminder_date=at).reminder_at, at)

    def test_changing_the_due_date_rearms_a_sent_reminder(self):
        t = self.make(reminder_enabled=True, reminder_type="before", reminder_offset_minutes=15)
        t.reminder_mark_sent()
        t = Task.objects.get(pk=t.pk)
        self.assertTrue(t.reminder_sent)
        t.due_date = self.due + timedelta(days=1)
        t.save()
        self.assertFalse(t.reminder_sent)
        self.assertEqual(t.reminder_at, self.due + timedelta(days=1, minutes=-15))

    def test_unrelated_edit_keeps_sent_flag(self):
        t = self.make(reminder_enabled=True, reminder_type="on_time")
        t.reminder_mark_sent()
        t = Task.objects.get(pk=t.pk)
        t.title = "Dentist (moved room)"
        t.save()
        self.assertTrue(t.reminder_sent)

    def test_description(self):
        self.assertEqual(self.make(reminder_enabled=True, reminder_type="before", reminder_offset_minutes=1440).reminder_description, "1 day before")
        self.assertEqual(self.make().reminder_description, "No reminder")


@FAST_HASHER
@PUSH_KEYS
class TaskFormReminderTests(TestCase):
    """The single 'Reminder' menu in the add-task form."""

    def setUp(self):
        self.user = CustomUser.objects.create_user(email="f@example.test", password="Xy!12345abc")
        self.client.force_login(self.user)
        self.due = (timezone.localtime() + timedelta(days=3)).replace(second=0, microsecond=0)

    def post(self, **extra):
        data = {"title": "Pay rent", "priority": "3", "description": "", "due_date": self.due.strftime("%Y-%m-%dT%H:%M"),
                "reminder": "none", "reminder_date": ""}
        data.update(extra)
        return self.client.post(reverse("Manager:dashboard"), data)

    def test_preset_before(self):
        self.post(reminder="30")
        t = Task.objects.get()
        self.assertEqual((t.reminder_enabled, t.reminder_type, t.reminder_offset_minutes), (True, "before", 30))
        self.assertEqual(t.reminder_at, self.due - timedelta(minutes=30))

    def test_at_due_time_and_none(self):
        self.post(reminder="on_time")
        self.assertEqual(Task.objects.get().reminder_at, self.due)
        Task.objects.all().delete()
        self.post(reminder="none")
        self.assertIsNone(Task.objects.get().reminder_at)

    def test_custom_time(self):
        at = self.due - timedelta(hours=3)
        self.post(reminder="custom", reminder_date=at.strftime("%Y-%m-%dT%H:%M"))
        self.assertEqual(Task.objects.get().reminder_at, at)

    def test_errors_are_shown_on_the_form(self):
        resp = self.post(reminder="custom")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Pick the date and time for your reminder.")
        resp = self.post(reminder="custom", reminder_date=(self.due + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M"))
        self.assertContains(resp, "can&#x27;t be after the due date")
        soon = (timezone.localtime() + timedelta(minutes=20)).strftime("%Y-%m-%dT%H:%M")
        resp = self.post(due_date=soon, reminder="1440")
        self.assertContains(resp, "already passed")
        self.assertFalse(Task.objects.exists())

    def test_title_only_form_keeps_the_chosen_due_date(self):
        # Used to be treated as "quick add" and get a default due date.
        self.post(reminder="60")
        t = Task.objects.get()
        self.assertEqual(t.due_date, self.due)
        self.assertEqual(t.reminder_offset_minutes, 60)

    def test_edit_form_shows_current_reminder_and_only_my_tags(self):
        from .forms import TaskForm
        mine = Tag.objects.create(user=self.user, name="mine")
        other = CustomUser.objects.create_user(email="o@example.test", password="Xy!12345abc")
        Tag.objects.create(user=other, name="theirs")
        t = Task.objects.create(user=self.user, title="X", due_date=self.due, reminder_enabled=True,
                                reminder_type="before", reminder_offset_minutes=45)
        form = TaskForm(instance=t, user=self.user)
        self.assertEqual(form.initial["reminder"], "45")
        self.assertIn(("45", "45 minutes before"), form.fields["reminder"].choices)
        self.assertEqual(list(form.fields["tags"].queryset), [mine])

    def test_overdue_task_can_be_edited(self):
        t = Task.objects.create(user=self.user, title="Late", due_date=timezone.now() - timedelta(days=1))
        due = timezone.localtime(t.due_date).strftime("%Y-%m-%dT%H:%M")
        self.client.post(reverse("Manager:dashboard"), {"task_id": t.pk, "title": "Late but renamed", "priority": "3",
                                                        "due_date": due, "reminder": "none"})
        t.refresh_from_db()
        self.assertEqual(t.title, "Late but renamed")

    def test_old_edit_page_redirects_to_dashboard_form(self):
        t = Task.objects.create(user=self.user, title="X", due_date=self.due)
        self.assertRedirects(self.client.get(reverse("Manager:task_edit", args=[t.pk])),
                             f"{reverse('Manager:dashboard')}?edit={t.pk}")


@FAST_HASHER
@PUSH_KEYS
class PushSendingTests(TestCase):
    """Sending reminders to devices (the push service is mocked)."""

    def setUp(self):
        self.user = CustomUser.objects.create_user(email="p@example.test", password="Xy!12345abc")
        self.now = timezone.now()

    def due_task(self, **kw):
        defaults = dict(user=self.user, title="Call mom", due_date=self.now + timedelta(minutes=30),
                        reminder_enabled=True, reminder_type="before", reminder_offset_minutes=30)
        defaults.update(kw)
        return Task.objects.create(**defaults)

    @mock.patch("Manager.push.webpush")
    def test_due_reminder_goes_to_every_device_once(self, webpush):
        from .reminder_check import check_and_send_reminders
        fake_sub(self.user, 1)
        fake_sub(self.user, 2, ua="Mozilla/5.0 (Windows NT 10.0) Chrome/130.0")
        task = self.due_task()
        self.assertEqual(check_and_send_reminders(self.now + timedelta(seconds=1)), (1, 2))
        self.assertEqual(webpush.call_count, 2)
        payload = json.loads(webpush.call_args.kwargs["data"])
        self.assertEqual(payload["title"], "⏰ Call mom")
        self.assertIn("Due in 30 minutes", payload["body"])
        self.assertEqual(payload["url"], reverse("Manager:task_detail", args=[task.pk]))
        self.assertEqual(webpush.call_args.kwargs["vapid_claims"], {"sub": "mailto:ops@example.test"})
        # Second run: nothing new.
        self.assertEqual(check_and_send_reminders(self.now + timedelta(minutes=1)), (0, 0))

    @mock.patch("Manager.push.webpush")
    def test_not_sent_early_or_for_finished_tasks(self, webpush):
        from .reminder_check import check_and_send_reminders
        fake_sub(self.user)
        self.due_task(reminder_offset_minutes=10)              # reminder in 20 minutes
        self.due_task(title="Done already", finished=True)
        self.assertEqual(check_and_send_reminders(self.now), (0, 0))
        webpush.assert_not_called()

    @mock.patch("Manager.push.webpush")
    def test_expired_devices_are_removed(self, webpush):
        from pywebpush import WebPushException
        from .models import PushSubscription
        from .reminder_check import check_and_send_reminders
        fake_sub(self.user)
        webpush.side_effect = WebPushException("gone", response=mock.Mock(status_code=410))
        task = self.due_task()
        # The only device is gone for good and email is off here: nothing could take it, so it is not retried.
        self.assertEqual(check_and_send_reminders(self.now + timedelta(seconds=1)), (0, 0))
        self.assertFalse(PushSubscription.objects.exists())
        task.refresh_from_db()
        self.assertTrue(task.reminder_sent)
        self.assertIsNone(task.reminder_next_try)

    @mock.patch("Manager.push.webpush")
    def test_management_command_once(self, webpush):
        from io import StringIO
        fake_sub(self.user)
        self.due_task(due_date=self.now - timedelta(minutes=1), reminder_type="on_time")
        out = StringIO()
        call_command("send_reminders", stdout=out)
        self.assertIn("1 reminder(s) delivered to 1 device(s)", out.getvalue())

    @override_settings(VAPID_PUBLIC_KEY="", VAPID_PRIVATE_KEY="")
    @mock.patch("Manager.push.webpush")
    def test_without_keys_nothing_is_sent(self, webpush):
        from .reminder_check import check_and_send_reminders
        fake_sub(self.user)
        self.due_task()
        self.assertEqual(check_and_send_reminders(self.now + timedelta(seconds=1)), (0, 0))
        webpush.assert_not_called()


@FAST_HASHER
@PUSH_KEYS
class PushEndpointTests(TestCase):
    """Turning notifications on/off for a device."""

    def setUp(self):
        self.user = CustomUser.objects.create_user(email="e@example.test", password="Xy!12345abc")
        self.client.force_login(self.user)
        self.sub = {"endpoint": "https://fcm.googleapis.com/fcm/send/abc", "keys": {"p256dh": "key", "auth": "secret"}}

    def post_json(self, name, data, **kw):
        return self.client.post(reverse(f"Manager:{name}"), json.dumps(data), content_type="application/json", **kw)

    def test_subscribe_and_unsubscribe(self):
        from .models import PushSubscription
        resp = self.post_json("push_subscribe", self.sub, HTTP_USER_AGENT="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0) Safari/604.1")
        self.assertEqual(resp.json()["device"], "Safari on iPhone/iPad")
        self.post_json("push_subscribe", self.sub)  # same device again: no duplicate
        self.assertEqual(PushSubscription.objects.count(), 1)
        self.post_json("push_unsubscribe", {"endpoint": self.sub["endpoint"]})
        self.assertFalse(PushSubscription.objects.exists())

    def test_rejects_bad_data_and_anonymous_users(self):
        self.assertEqual(self.post_json("push_subscribe", {"endpoint": "http://insecure"}).status_code, 400)
        self.client.logout()
        self.assertEqual(self.post_json("push_subscribe", self.sub).status_code, 302)

    @override_settings(VAPID_PUBLIC_KEY="", VAPID_PRIVATE_KEY="")
    def test_subscribe_without_server_keys(self):
        self.assertEqual(self.post_json("push_subscribe", self.sub).status_code, 503)

    @mock.patch("Manager.push.webpush")
    def test_send_test_notification(self, webpush):
        fake_sub(self.user)
        resp = self.client.post(reverse("Manager:push_test"))
        self.assertEqual(resp.json(), {"ok": True, "devices": 1, "delivered": 1})

    def test_remove_device_only_mine(self):
        other = CustomUser.objects.create_user(email="x@example.test", password="Xy!12345abc")
        theirs = fake_sub(other)
        self.assertEqual(self.client.post(reverse("Manager:push_remove_device", args=[theirs.pk])).status_code, 404)
        mine = fake_sub(self.user, 5)
        self.client.post(reverse("Manager:push_remove_device", args=[mine.pk]))
        self.assertFalse(type(mine).objects.filter(pk=mine.pk).exists())

    def test_service_worker_and_manifest(self):
        sw = self.client.get("/sw.js")
        self.assertEqual(sw["Content-Type"], "application/javascript")
        self.assertEqual(sw["Service-Worker-Allowed"], "/")
        self.assertContains(sw, "showNotification")
        manifest = self.client.get("/manifest.webmanifest").json()
        self.assertEqual(manifest["start_url"], "/dashboard/")

    def test_pages_include_push_setup(self):
        for name in ["dashboard", "profile"]:
            resp = self.client.get(reverse(f"Manager:{name}"))
            self.assertContains(resp, 'data-public-key="test-public"', msg_prefix=name)
            self.assertContains(resp, "push.js", msg_prefix=name)
        self.assertContains(self.client.get(reverse("Manager:profile")), "Reminder notifications")


@FAST_HASHER
class AchievementTests(TestCase):
    """Unlocking achievements, tiers, the profile section and the unlock popup."""

    def setUp(self):
        self.user = CustomUser.objects.create_user(email="ach@example.test", password="Xy!12345abc")
        self.client.force_login(self.user)

    def codes(self):
        from .models import UserAchievement
        return set(UserAchievement.objects.filter(user=self.user).values_list("code", flat=True))

    def test_definitions_are_valid(self):
        from .achievements import ACHIEVEMENTS, TIERS, user_metrics
        codes = [a.code for a in ACHIEVEMENTS]
        self.assertEqual(len(codes), len(set(codes)), "codes must be unique")
        metrics = user_metrics(self.user)
        for a in ACHIEVEMENTS:
            self.assertIn(a.tier, TIERS, a.code)
            self.assertIn(a.metric, metrics, a.code)
            self.assertTrue(a.icon and a.name and a.description, a.code)
        self.assertEqual({a.tier for a in ACHIEVEMENTS}, set(TIERS))  # every tier is used

    def test_nothing_unlocked_for_a_new_user(self):
        from .achievements import check_achievements
        CustomUser.objects.create_user(email="leader@example.test", password="x", scores=500)
        for i in range(10):
            CustomUser.objects.create_user(email=f"other{i}@example.test", password="x", scores=100 + i)
        self.assertEqual(check_achievements(self.user), [])

    def test_completing_first_task_unlocks_first_step(self):
        task = Task.objects.create(user=self.user, title="T", due_date=timezone.now() + timedelta(days=1))
        self.client.post(reverse("Manager:complete_task", args=[task.pk]))
        self.assertIn("first_task", self.codes())

    def test_thresholds(self):
        from .achievements import check_achievements
        self.user.scores = 120
        self.user.longest_streak = 8
        self.user.total_completed_tasks = 55
        self.user.save()
        new = {ua.code for ua in check_achievements(self.user)}
        for code in ("points_100", "streak_3", "streak_7", "first_task", "tasks_10", "tasks_50"):
            self.assertIn(code, new)
        for code in ("points_500", "streak_30", "tasks_200"):
            self.assertNotIn(code, new)
        self.assertEqual(check_achievements(self.user), [])  # never unlocked twice

    def test_goals_tags_recurring_and_rank(self):
        from .achievements import check_achievements
        Goal.objects.create(user=self.user, title="G", status="completed")
        for i in range(5):
            Tag.objects.create(user=self.user, name=f"t{i}")
        task = Task.objects.create(user=self.user, title="R", due_date=timezone.now() + timedelta(days=1))
        rec = RecurringTasks.objects.create(user=self.user, title="R")
        task.recurring_series = rec
        task.save()
        check_achievements(self.user)  # the user is alone, so also #1
        self.assertTrue({"first_goal", "goal_done", "tags_5", "first_recurring", "top_10", "rank_1"} <= self.codes())

    def test_time_of_day_achievements(self):
        from .achievements import check_achievements
        local_morning = timezone.localtime().replace(hour=6, minute=30)
        Task.objects.create(user=self.user, title="Run", due_date=local_morning, finished=True, completed_at=local_morning)
        check_achievements(self.user)
        self.assertIn("early_bird", self.codes())
        self.assertNotIn("night_owl", self.codes())

    def test_profile_shows_eight_then_more_button(self):
        resp = self.client.get(reverse("Manager:profile"))
        ach = resp.context["achievements"]
        self.assertEqual(ach["total"], 26)
        self.assertContains(resp, 'id="achMore"')
        self.assertContains(resp, "Show all achievements (18 more)")
        self.assertEqual(resp.content.decode().count("ach-hidden"), 18)

    def test_profile_orders_unlocked_toughest_first(self):
        from .achievements import achievement_overview, check_achievements
        self.user.scores = 1200
        self.user.total_completed_tasks = 1
        self.user.save()
        check_achievements(self.user)
        items = achievement_overview(self.user)["items"]
        self.assertTrue(items[0]["unlocked"])
        # Alone on the leaderboard, so also #1: "Champion" (platinum) comes before gold and bronze ones.
        self.assertEqual([i["a"].tier for i in items[:2]], ["platinum", "gold"])
        unlocked = [i for i in items if i["unlocked"]]
        self.assertEqual(items[:len(unlocked)], unlocked)

    def test_unlock_popup_shows_once(self):
        self.user.scores = 150
        self.user.save()
        resp = self.client.get(reverse("Manager:dashboard"))
        self.assertContains(resp, "Achievement unlocked")
        self.assertContains(resp, "Century")
        self.client.post(reverse("Manager:achievements_seen"))
        self.assertNotContains(self.client.get(reverse("Manager:dashboard")), 'id="achUnlock"')

    def test_popup_shows_three_then_summary(self):
        self.user.scores = 1200          # 3 point achievements
        self.user.total_completed_tasks = 60  # + 3 task achievements
        self.user.save()
        resp = self.client.get(reverse("Manager:profile"))
        html = resp.content.decode()
        self.assertEqual(html.count("data-ach-card hidden"), 4)  # 3 cards + "+N more"
        self.assertIn("more achievement", html)

    def test_badges_render_with_tier_shape_and_lock(self):
        from django.template import Context, Template
        from .achievements import BY_CODE
        tpl = Template("{% load achievement_tags %}{% achievement_badge a unlocked=u size='md' %}")
        gold = tpl.render(Context({"a": BY_CODE["tasks_200"], "u": True}))
        locked = tpl.render(Context({"a": BY_CODE["streak_100"], "u": False}))
        self.assertIn("ach-gold", gold)
        self.assertIn("fa-cogs", gold)
        self.assertNotIn("fa-lock", gold)
        self.assertIn("ach-diamond", locked)
        self.assertIn("ach-locked", locked)
        self.assertIn("fa-lock", locked)

    def test_player_profile_shows_unlocked_badges(self):
        from .models import UserAchievement
        other = CustomUser.objects.create_user(email="star@example.test", password="x", scores=999)
        UserAchievement.objects.create(user=other, code="points_500", seen=True)
        resp = self.client.get(reverse("Manager:player_profile", args=[other.pk]))
        self.assertContains(resp, "High Scorer")
        self.assertEqual(len(resp.context["player_achievements"]), 1)


@FAST_HASHER
class TutorialTests(TestCase):
    """The guided tour for new users."""

    def setUp(self):
        self.user = CustomUser.objects.create_user(email="new@example.test", password="Xy!12345abc")
        self.client.force_login(self.user)

    def config(self, url):
        resp = self.client.get(url)
        return resp, resp.context["tour_config"]

    def test_new_users_get_the_tour_automatically(self):
        resp, cfg = self.config(reverse("Manager:dashboard"))
        self.assertTrue(cfg["autostart"])
        self.assertEqual(cfg["page"], "dashboard")
        self.assertContains(resp, 'id="tm-tour-config"')
        self.assertContains(resp, "tour.js")

    def test_skip_or_finish_stops_autostart(self):
        self.client.post(reverse("Manager:tutorial_done"), {"skipped": "1"})
        self.user.refresh_from_db()
        self.assertIsNotNone(self.user.tutorial_completed_at)
        self.assertTrue(self.user.tutorial_skipped)
        _, cfg = self.config(reverse("Manager:dashboard"))
        self.assertFalse(cfg["autostart"])
        self.client.post(reverse("Manager:tutorial_done"), {"skipped": "0"})
        self.user.refresh_from_db()
        self.assertFalse(self.user.tutorial_skipped)

    def test_done_endpoint_needs_login_and_post(self):
        self.assertEqual(self.client.get(reverse("Manager:tutorial_done")).status_code, 405)
        self.client.logout()
        self.assertEqual(self.client.post(reverse("Manager:tutorial_done")).status_code, 302)

    def test_page_keys(self):
        for name, key in [("dashboard", "dashboard"), ("goallist", "goals"), ("leader-board", "leaderboard"), ("profile", "profile")]:
            _, cfg = self.config(reverse(f"Manager:{name}"))
            self.assertEqual(cfg["page"], key, name)
        self.assertEqual(self.client.get(reverse("Manager:control_panel")).status_code, 403)  # not a superuser

    def test_every_tour_target_exists_on_its_page(self):
        import re
        from django.conf import settings as dj_settings
        js = (dj_settings.BASE_DIR / "static" / "Manager" / "js" / "tour.js").read_text(encoding="utf-8")
        steps = re.findall(r'page: "(\w+)", target: \'\[data-tour="([\w-]+)"\]\'', js)
        self.assertGreaterEqual(len(steps), 10)
        urls = {"dashboard": "dashboard", "goals": "goallist", "leaderboard": "leader-board", "profile": "profile"}
        pages = {key: self.client.get(reverse(f"Manager:{name}")).content.decode() for key, name in urls.items()}
        for page, target in steps:
            self.assertIn(f'data-tour="{target}"', pages[page], f"{target} missing on {page}")

    def test_replay_links(self):
        self.assertContains(self.client.get(reverse("Manager:dashboard")), 'href="?tour=start"')
        self.assertContains(self.client.get(reverse("Manager:profile")), "?tour=start")

    def test_existing_users_were_marked_as_done_by_migration(self):
        import importlib
        from django.apps import apps as real_apps
        migration = importlib.import_module("Manager.migrations.0011_tutorial")
        CustomUser.objects.filter(pk=self.user.pk).update(tutorial_completed_at=None, tutorial_skipped=False)
        migration.existing_users_have_seen_it(real_apps, None)
        self.user.refresh_from_db()
        self.assertIsNotNone(self.user.tutorial_completed_at)
        self.assertTrue(self.user.tutorial_skipped)

    def test_signup_logs_you_in_and_starts_the_tour(self):
        # Regression: sign-up used to save the form twice, which logged the new user out again.
        self.client.logout()
        self.client.post(reverse("Manager:register"), {
            "email": "fresh@example.test", "password1": "Tasky!Pass123", "password2": "Tasky!Pass123"})
        resp = self.client.get(reverse("Manager:dashboard"))
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.context["tour_config"]["autostart"])


@FAST_HASHER
class PointRulesTests(TestCase):
    """The rules the tour explains: +5 per task (first 10 a day), +10 at the 3rd task, +5 first visit."""

    def setUp(self):
        self.user = CustomUser.objects.create_user(email="pts@example.test", password="Xy!12345abc")
        self.client.force_login(self.user)

    def complete(self, n):
        for i in range(n):
            t = Task.objects.create(user=self.user, title=f"T{i}", due_date=timezone.now() + timedelta(days=1))
            self.client.post(reverse("Manager:complete_task", args=[t.pk]))
        self.user.refresh_from_db()

    def test_the_example_day_from_the_tour(self):
        self.client.get(reverse("Manager:dashboard"))   # first visit today: +5
        self.complete(3)                                  # 3 × 5 + 10 bonus
        self.assertEqual(self.user.scores, 30)

    def test_daily_maximum_is_65(self):
        self.client.get(reverse("Manager:dashboard"))
        self.complete(12)                                 # tasks 11 and 12 earn nothing
        self.assertEqual(self.user.scores, 65)
        self.assertEqual(self.user.total_completed_tasks, 12)

    def test_visit_bonus_only_once_a_day(self):
        self.client.get(reverse("Manager:dashboard"))
        self.client.get(reverse("Manager:dashboard"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.scores, 5)

    def test_tour_text_matches_these_rules(self):
        from django.conf import settings as dj_settings
        js = (dj_settings.BASE_DIR / "static" / "Manager" / "js" / "tour.js").read_text(encoding="utf-8")
        for fact in ('"+5", "for every task you complete"', "first 10 tasks", '"+10", "daily bonus"', "3rd task",
                     '"+5", "daily visit"', "<b>30 points</b>", "<b>65</b>"):
            self.assertIn(fact, js)

    def test_tour_has_points_step_and_review_question(self):
        from django.conf import settings as dj_settings
        js = (dj_settings.BASE_DIR / "static" / "Manager" / "js" / "tour.js").read_text(encoding="utf-8")
        self.assertIn('type: "points"', js)
        self.assertIn("Did that all make sense?", js)
        self.assertIn('data-tour-act="review"', js)
        self.assertIn("back to the questions", js)
        topics = __import__("re").findall(r'topic: "([^"]+)"', js)
        self.assertIn("Earning points", topics)
        self.assertGreaterEqual(len(topics), 8)


@FAST_HASHER
class OverlayCoordinationTests(TestCase):
    """The tour, the achievement popup and the form modals must never open at the same time."""

    def setUp(self):
        # A brand-new user who also has an achievement waiting: the situation that used to clash.
        self.user = CustomUser.objects.create_user(email="clash@example.test", password="Xy!12345abc", scores=150)
        self.client.force_login(self.user)

    def html(self, name, query=""):
        return self.client.get(reverse(f"Manager:{name}") + query).content.decode()

    def test_coordinator_loads_before_the_layers_on_every_page(self):
        for name in ("dashboard", "profile", "leader-board", "goallist"):
            html = self.html(name)
            self.assertIn("Manager/js/overlay.js", html, name)
            start = html.index("Manager/js/overlay.js")
            self.assertLess(start, html.index("</head>"), f"{name}: overlay.js must load in <head>")
            if "tour.js" in html:
                self.assertLess(start, html.index("tour.js"), name)

    def test_tour_and_achievements_on_the_same_page_both_wait_their_turn(self):
        html = self.html("dashboard")
        self.assertIn('id="tm-tour-config"', html)       # the tour wants to start…
        self.assertIn('id="achUnlock"', html)            # …and an achievement is waiting
        self.assertIn("TMOverlay.request('achievements'", html)
        self.assertNotIn("setTimeout(function () { layer.hidden = false; next(); }, 450)", html)

    def test_open_forms_hold_the_screen(self):
        self.assertIn("TMOverlay.hold('task-form')", self.html("dashboard", "?show_form=1"))
        self.assertIn("TMOverlay.hold('tag-form')", self.html("dashboard", "?show_tag_form=1"))
        self.assertNotIn("TMOverlay.hold(", self.html("dashboard"))

    def test_scripts_use_the_coordinator(self):
        from django.conf import settings as dj_settings
        js_dir = dj_settings.BASE_DIR / "static" / "Manager" / "js"
        tour = (js_dir / "tour.js").read_text(encoding="utf-8")
        self.assertIn('TMOverlay.request("tour"', tour)
        self.assertIn('TMOverlay.release("tour")', tour)
        overlay = (js_dir / "overlay.js").read_text(encoding="utf-8")
        self.assertIn("PRIORITY = { modal: 100, tour: 50, achievements: 20 }", overlay)


@FAST_HASHER
class DateTimePickerTests(TestCase):
    """Exact due times (e.g. 9:01 PM) are saved and shown; the picker is on every date form."""

    def setUp(self):
        self.user = CustomUser.objects.create_user(email="clock@example.test", password="Xy!12345abc")
        self.client.force_login(self.user)
        self.day = (timezone.localdate() + timedelta(days=2)).isoformat()

    def test_task_due_at_an_exact_minute(self):
        self.client.post(reverse("Manager:dashboard"), {
            "title": "Call grandma", "priority": "3", "due_date": f"{self.day}T21:01", "reminder": "none"})
        task = Task.objects.get()
        local = timezone.localtime(task.due_date)
        self.assertEqual((local.hour, local.minute), (21, 1))
        # Shown in 12-hour time…
        self.assertContains(self.client.get(reverse("Manager:dashboard")), "9:01 PM")
        self.assertContains(self.client.get(reverse("Manager:task_detail", args=[task.pk])), "9:01 PM")
        # …and the edit form gives the picker the exact value back.
        edit = self.client.get(reverse("Manager:dashboard") + f"?edit={task.pk}")
        self.assertContains(edit, f'value="{self.day}T21:01"')

    def test_reminder_at_an_exact_minute(self):
        self.client.post(reverse("Manager:dashboard"), {
            "title": "Pills", "priority": "3", "due_date": f"{self.day}T21:30",
            "reminder": "custom", "reminder_date": f"{self.day}T21:01"})
        self.assertEqual(timezone.localtime(Task.objects.get().reminder_at).strftime("%H:%M"), "21:01")

    def test_picker_is_loaded_where_dates_are_picked(self):
        pages = [reverse("Manager:dashboard") + "?show_form=1", reverse("Manager:goal_create")]
        task = Task.objects.create(user=self.user, title="R", due_date=timezone.now() + timedelta(days=1))
        pages.append(reverse("Manager:recurring_create", args=[task.pk]))
        for url in pages:
            html = self.client.get(url).content.decode()
            self.assertIn("datetime-picker.js", html, url)
            self.assertIn("datetime-picker.css", html, url)

    def test_due_and_reminder_fields_warn_about_the_past(self):
        html = self.client.get(reverse("Manager:dashboard") + "?show_form=1").content.decode()
        import re
        for name in ("due_date", "reminder_date"):
            tag = re.search(rf'<input[^>]*name="{name}"[^>]*>', html).group(0)
            self.assertIn("data-dtp-future", tag, name)
            self.assertIn('type="datetime-local"', tag, name)
        start = re.search(r'<input[^>]*name="start_date"[^>]*>', html).group(0)
        self.assertNotIn("data-dtp-future", start)

    def test_goal_dates_still_save(self):
        self.client.post(reverse("Manager:goal_create"), {
            "title": "Learn Spanish", "status": "pending", "priority": 2, "progress_percentage": 0,
            "start_date": self.day, "due_date": "2027-06-30"})
        goal = Goal.objects.get()
        self.assertEqual(goal.due_date.isoformat(), "2027-06-30")


@FAST_HASHER
class DjangoAdminThemeTests(TestCase):
    """The restyled Django admin: theme, branding, start page and every model page."""

    def setUp(self):
        self.boss = CustomUser.objects.create_superuser(email="boss@example.test", password="Xy!12345abc")
        self.member = CustomUser.objects.create_user(email="m@example.test", password="Xy!12345abc", scores=40)
        self.task = Task.objects.create(user=self.member, title="T", due_date=timezone.now() + timedelta(days=1))
        Goal.objects.create(user=self.member, title="G", progress_percentage=30)
        Tag.objects.create(user=self.member, name="work", color="#7c6df0")
        self.client.force_login(self.boss)

    def test_login_page_is_themed(self):
        self.client.logout()
        resp = self.client.get("/admin/login/")
        self.assertContains(resp, "Manager/css/admin-theme.css")
        self.assertContains(resp, "tm-logo")
        self.assertContains(resp, "TaskMaster Admin")

    def test_start_page_has_welcome_panel_and_links(self):
        resp = self.client.get("/admin/")
        self.assertContains(resp, "tm-welcome")
        self.assertContains(resp, reverse("Manager:control_panel"))
        self.assertContains(resp, 'href="/dashboard/"')  # "View site"
        self.assertContains(resp, "Open tasks")

    def test_every_model_page_loads(self):
        from django.contrib import admin as dj_admin
        from django.urls import reverse as rev
        for model in dj_admin.site._registry:
            opts = model._meta
            if opts.app_label != "Manager":
                continue
            url = rev(f"admin:{opts.app_label}_{opts.model_name}_changelist")
            self.assertEqual(self.client.get(url).status_code, 200, url)
        for obj in (self.member, self.task):
            url = rev(f"admin:Manager_{obj._meta.model_name}_change", args=[obj.pk])
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_user_list_shows_roles_and_status(self):
        resp = self.client.get(reverse("admin:Manager_customuser_changelist"))
        self.assertContains(resp, "Superuser")
        self.assertContains(resp, "Active")

    def test_non_staff_cannot_open_admin(self):
        self.client.force_login(self.member)
        self.assertEqual(self.client.get("/admin/").status_code, 302)


@FAST_HASHER
class AuditRegressionTests(TestCase):
    """Bugs found in the full project check; each test keeps one of them fixed."""

    def setUp(self):
        self.user = CustomUser.objects.create_user(email="audit@example.test", password="Xy!12345abc")
        self.client.force_login(self.user)

    def task(self, **kw):
        return Task.objects.create(user=self.user, title=kw.pop("title", "T"), due_date=timezone.now() + timedelta(days=1), **kw)

    def test_duplicate_tag_name_is_a_friendly_error_not_a_crash(self):
        self.client.post(reverse("Manager:add_tag"), {"name": "Work", "color": "#ff0000"})
        resp = self.client.post(reverse("Manager:add_tag"), {"name": "work", "color": "#00ff00"}, follow=True)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "You already have a tag called")
        self.assertEqual(Tag.objects.filter(user=self.user).count(), 1)

    def test_tag_delete_shows_message_and_rejects_get(self):
        tag = Tag.objects.create(user=self.user, name="x")
        self.assertEqual(self.client.get(reverse("Manager:tag_delete", args=[tag.pk])).status_code, 405)  # was a 500
        resp = self.client.post(reverse("Manager:tag_delete", args=[tag.pk]), follow=True)
        self.assertFalse(Tag.objects.filter(pk=tag.pk).exists())
        self.assertContains(resp, "was deleted")

    def test_add_tag_page_redirects_to_the_dashboard_form(self):
        self.assertRedirects(self.client.get(reverse("Manager:add_tag")), reverse("Manager:dashboard") + "?show_tag_form=1",
                             fetch_redirect_response=False)

    def test_restore_and_complete_again_does_not_farm_points(self):
        t = self.task()
        self.client.post(reverse("Manager:complete_task", args=[t.pk]))
        self.user.refresh_from_db()
        first = (self.user.scores, self.user.total_completed_tasks, self.user.TCTC)
        self.client.post(reverse("Manager:restore_task", args=[t.pk]))
        t.refresh_from_db()
        self.assertIsNone(t.completed_at)                    # restore clears the old completion time
        resp = self.client.post(reverse("Manager:complete_task", args=[t.pk]), follow=True)
        self.user.refresh_from_db()
        self.assertEqual((self.user.scores, self.user.total_completed_tasks, self.user.TCTC), first)
        self.assertContains(resp, "already counted")

    def test_edit_form_cannot_mark_a_task_finished(self):
        t = self.task()
        due = timezone.localtime(t.due_date).strftime("%Y-%m-%dT%H:%M")
        self.client.post(reverse("Manager:dashboard"), {"task_id": t.pk, "title": "T", "priority": "3", "due_date": due,
                                                        "reminder": "none", "finished": "on"})
        t.refresh_from_db()
        self.assertFalse(t.finished)   # completing goes through the check button (points, streak, achievements)
        from .forms import TaskForm
        self.assertNotIn("finished", TaskForm().fields)

    def test_visit_bonus_not_lost_when_completing_first_thing_in_the_day(self):
        t = self.task()
        self.client.post(reverse("Manager:complete_task", args=[t.pk]))   # before opening the dashboard today
        self.user.refresh_from_db()
        self.assertEqual(self.user.scores, 10)   # +5 visit bonus, +5 for the task
        self.client.get(reverse("Manager:dashboard"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.scores, 10)   # and the bonus isn't given twice

    def test_goal_delete_shows_message(self):
        g = Goal.objects.create(user=self.user, title="G")
        resp = self.client.post(reverse("Manager:goal_delete", args=[g.pk]), follow=True)
        self.assertFalse(Goal.objects.filter(pk=g.pk).exists())
        self.assertContains(resp, "Goal deleted successfully.")

    def test_goal_cannot_end_before_it_starts(self):
        resp = self.client.post(reverse("Manager:goal_create"), {
            "title": "Backwards", "status": "pending", "priority": 2, "progress_percentage": 0,
            "start_date": "2027-05-10", "due_date": "2027-05-01"})
        self.assertContains(resp, "can&#x27;t be before the start date")
        self.assertFalse(Goal.objects.exists())

    def test_goal_page_statistics(self):
        Goal.objects.create(user=self.user, title="A", status="completed", progress_percentage=100)
        Goal.objects.create(user=self.user, title="B", status="in_progress", progress_percentage=50)
        Goal.objects.create(user=self.user, title="C", status="pending", progress_percentage=0)
        ctx = self.client.get(reverse("Manager:goallist")).context
        self.assertEqual((ctx["completed_goals"], ctx["in_progress_goals"], ctx["avg_progress"]), (1, 1, 50))

    def test_already_finished_tasks_were_marked_as_counted(self):
        import importlib
        from django.apps import apps as real_apps
        t = self.task(finished=True)
        Task.objects.filter(pk=t.pk).update(points_counted=False)
        importlib.import_module("Manager.migrations.0012_task_points_counted").mark_finished_tasks_as_counted(real_apps, None)
        t.refresh_from_db()
        self.assertTrue(t.points_counted)


@FAST_HASHER
class PasswordResetTests(TestCase):
    """'Forgot password?' on the login page: email a link, then choose a new password."""

    def setUp(self):
        self.user = CustomUser.objects.create_user(email="forgot@example.test", password="Xy!12345abc")

    def test_login_page_links_to_reset(self):
        html = self.client.get(reverse("Manager:login")).content.decode()
        self.assertIn(reverse("Manager:password_reset"), html)
        self.assertNotIn('href="#"', html)

    def test_full_reset_flow(self):
        from django.core import mail
        import re
        resp = self.client.post(reverse("Manager:password_reset"), {"email": "forgot@example.test"})
        self.assertRedirects(resp, reverse("Manager:password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].subject, "Reset your TaskMaster password")
        link = re.search(r"https?://[^/]+(/dashboard/password-reset/\S+/)", mail.outbox[0].body).group(1)
        page = self.client.get(link, follow=True)
        self.assertTrue(page.context["validlink"])
        resp = self.client.post(page.redirect_chain[-1][0], {"new_password1": "Nw!98765xyz", "new_password2": "Nw!98765xyz"})
        self.assertRedirects(resp, reverse("Manager:password_reset_complete"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Nw!98765xyz"))
        # The link only works once.
        self.assertFalse(self.client.get(link, follow=True).context["validlink"])

    def test_unknown_or_banned_email_sends_nothing_but_looks_the_same(self):
        from django.core import mail
        resp = self.client.post(reverse("Manager:password_reset"), {"email": "nobody@example.test"})
        self.assertRedirects(resp, reverse("Manager:password_reset_done"))
        self.user.is_active = False
        self.user.save()
        self.client.post(reverse("Manager:password_reset"), {"email": "forgot@example.test"})
        self.assertEqual(len(mail.outbox), 0)

    def test_all_reset_pages_render(self):
        for name in ("password_reset", "password_reset_done", "password_reset_complete"):
            self.assertEqual(self.client.get(reverse(f"Manager:{name}")).status_code, 200, name)
        bad = self.client.get(reverse("Manager:password_reset_confirm", args=["xx", "bad-token"]))
        self.assertContains(bad, "This link doesn")


@FAST_HASHER
class TaskTimeAndSubtaskTests(TestCase):
    """Estimated time, logging time spent, and subtasks."""

    def setUp(self):
        self.user = CustomUser.objects.create_user(email="time@example.test", password="Xy!12345abc")
        self.other = CustomUser.objects.create_user(email="other-t@example.test", password="Xy!12345abc")
        self.client.force_login(self.user)
        self.due = (timezone.localtime() + timedelta(days=2)).replace(second=0, microsecond=0)
        self.task = Task.objects.create(user=self.user, title="Write report", due_date=self.due, estimated_minutes=60)

    def post_task(self, **extra):
        data = {"title": "Step", "priority": "3", "description": "", "due_date": self.due.strftime("%Y-%m-%dT%H:%M"),
                "reminder": "none", "reminder_date": ""}
        data.update(extra)
        return self.client.post(reverse("Manager:dashboard"), data)

    def test_log_time_adds_up_and_resets(self):
        url = reverse("Manager:log_time", args=[self.task.pk])
        self.assertRedirects(self.client.post(url, {"minutes": "30"}), reverse("Manager:task_detail", args=[self.task.pk]))
        self.client.post(url, {"minutes": "45"})
        self.task.refresh_from_db()
        self.assertEqual(self.task.spent_minutes, 75)
        self.assertTrue(self.task.over_estimate)
        self.assertEqual(self.task.spent_display, "1 h 15 min")
        self.assertEqual(self.task.time_progress, 100)
        self.client.post(url, {"reset": "1"})
        self.task.refresh_from_db()
        self.assertEqual(self.task.spent_minutes, 0)

    def test_log_time_rejects_bad_amounts_and_other_users(self):
        url = reverse("Manager:log_time", args=[self.task.pk])
        for bad in ("0", "-5", "abc", "100000"):
            self.client.post(url, {"minutes": bad})
        self.task.refresh_from_db()
        self.assertEqual(self.task.spent_minutes, 0)
        self.assertEqual(self.client.get(url).status_code, 405)   # POST only
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(url, {"minutes": "10"}).status_code, 404)

    def test_estimate_and_parent_from_the_form(self):
        self.post_task(estimated_minutes="90", parent_task=str(self.task.pk))
        child = Task.objects.get(title="Step")
        self.assertEqual((child.estimated_minutes, child.parent_task), (90, self.task))
        detail = self.client.get(reverse("Manager:task_detail", args=[self.task.pk]))
        self.assertEqual(list(detail.context["subtasks"]), [child])

    def test_parent_choices_are_safe(self):
        from .forms import TaskForm
        child = Task.objects.create(user=self.user, title="Child", due_date=self.due, parent_task=self.task)
        grandchild = Task.objects.create(user=self.user, title="Grandchild", due_date=self.due, parent_task=child)
        Task.objects.create(user=self.other, title="Not mine", due_date=self.due)
        Task.objects.create(user=self.user, title="Finished", due_date=self.due, finished=True)
        # Never itself or its own subtasks (that would make a loop), never other users' or finished tasks.
        choices = set(TaskForm(instance=self.task, user=self.user).fields["parent_task"].queryset.values_list("title", flat=True))
        self.assertEqual(choices, set())
        choices = set(TaskForm(user=self.user).fields["parent_task"].queryset.values_list("title", flat=True))
        self.assertEqual(choices, {"Write report", "Child", "Grandchild"})
        self.assertEqual(self.task.subtree_ids(), {self.task.pk, child.pk, grandchild.pk})

    def test_add_subtask_link_prefills_the_parent(self):
        resp = self.client.get(reverse("Manager:dashboard") + f"?show_form=1&parent={self.task.pk}")
        self.assertEqual(resp.context["task_form"].initial.get("parent_task"), self.task.pk)
        other_task = Task.objects.create(user=self.other, title="Theirs", due_date=self.due)
        resp = self.client.get(reverse("Manager:dashboard") + f"?show_form=1&parent={other_task.pk}")
        self.assertIsNone(resp.context["task_form"].initial.get("parent_task"))

    def test_detail_page_shows_overdue_and_one_priority_emoji(self):
        late = Task.objects.create(user=self.user, title="Late", due_date=timezone.now() - timedelta(hours=1), priority="5")
        html = self.client.get(reverse("Manager:task_detail", args=[late.pk])).content.decode()
        self.assertIn("Overdue", html)
        self.assertEqual(html.count("⚡"), 1)


@FAST_HASHER
class DashboardSearchSortTests(TestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(email="sort@example.test", password="Xy!12345abc")
        self.client.force_login(self.user)
        due = timezone.now() + timedelta(days=1)
        for title, prio in (("Neither", "3"), ("Urgent only", "2"), ("Do first", "5"), ("No priority", "1"), ("Plan it", "4")):
            Task.objects.create(user=self.user, title=title, priority=prio, due_date=due, description=f"about {title}")

    def titles(self, query):
        return [t.title for t in self.client.get(reverse("Manager:dashboard") + query).context["tasks"]]

    def test_sort_by_priority_puts_the_most_important_first(self):
        self.assertEqual(self.titles("?sort=priority"), ["Do first", "Plan it", "Urgent only", "Neither", "No priority"])

    def test_search_title_and_description(self):
        self.assertEqual(self.titles("?q=plan"), ["Plan it"])
        self.assertEqual(self.titles("?q=ABOUT do"), ["Do first"])
        resp = self.client.get(reverse("Manager:dashboard") + "?q=zzz")
        self.assertTrue(resp.context["filtering"])
        self.assertContains(resp, "No tasks match your search or filters")

    def test_filter_menus_have_clear_labels(self):
        html = self.client.get(reverse("Manager:dashboard")).content.decode()
        for label in ("All Tags", "Any Reminder", "Any Status", "Sort: Priority", "Search tasks"):
            self.assertIn(label, html)
        self.assertNotIn("---------", html)

    def test_priority_options_are_all_different(self):
        labels = [label for _, label in Task.PRIORITY]
        self.assertEqual(len(set(labels)), len(labels))
        self.assertIn("\U0001f4cb No priority", labels)


@FAST_HASHER
class NoDeadLinksTests(TestCase):
    """Pages that used to have links going nowhere."""

    def setUp(self):
        self.user = CustomUser.objects.create_user(email="links@example.test", password="Xy!12345abc")
        self.client.force_login(self.user)
        self.task = Task.objects.create(user=self.user, title="T", due_date=timezone.now() + timedelta(days=1))
        self.goal = Goal.objects.create(user=self.user, title="G")

    def test_app_pages_have_no_empty_links(self):
        urls = [reverse("Manager:goallist"), reverse("Manager:goal_create"), reverse("Manager:goal_update", args=[self.goal.pk]),
                reverse("Manager:recurring_create", args=[self.task.pk]), reverse("Manager:leader-board"),
                reverse("Manager:task_detail", args=[self.task.pk])]
        for url in urls:
            html = self.client.get(url).content.decode()
            self.assertNotIn('href="#"', html, url)
            if 'class="sidebar"' in html:
                self.assertIn(reverse("Manager:leader-board"), html, url)

    def test_delete_confirmation_pages_use_the_app_layout(self):
        for url in (reverse("Manager:task_delete", args=[self.task.pk]), reverse("Manager:goal_delete", args=[self.goal.pk])):
            resp = self.client.get(url)
            self.assertTemplateUsed(resp, "Manager/app_base.html")
            self.assertContains(resp, "Yes, delete it")


@FAST_HASHER
class TaskStopwatchTests(TestCase):
    """The clock on a task: start, stop (time is added), one at a time, and stopped by completing."""

    def setUp(self):
        self.user = CustomUser.objects.create_user(email="clock@example.test", password="Xy!12345abc")
        self.client.force_login(self.user)
        due = timezone.now() + timedelta(days=1)
        self.a = Task.objects.create(user=self.user, title="A", due_date=due, estimated_minutes=60)
        self.b = Task.objects.create(user=self.user, title="B", due_date=due)

    def toggle(self, task, **extra):
        return self.client.post(reverse("Manager:task_timer", args=[task.pk]), extra)

    def test_start_then_stop_adds_the_time(self):
        self.toggle(self.a)
        self.a.refresh_from_db()
        self.assertTrue(self.a.timer_running)
        Task.objects.filter(pk=self.a.pk).update(timer_started_at=timezone.now() - timedelta(minutes=25, seconds=10))
        self.toggle(self.a)
        self.a.refresh_from_db()
        self.assertFalse(self.a.timer_running)
        self.assertEqual(self.a.spent_minutes, 25)

    def test_only_one_stopwatch_runs(self):
        self.toggle(self.a)
        Task.objects.filter(pk=self.a.pk).update(timer_started_at=timezone.now() - timedelta(minutes=10))
        self.toggle(self.b)
        self.a.refresh_from_db(); self.b.refresh_from_db()
        self.assertFalse(self.a.timer_running)
        self.assertEqual(self.a.spent_minutes, 10)
        self.assertTrue(self.b.timer_running)

    def test_forgotten_stopwatch_is_capped(self):
        self.a.start_timer(now=timezone.now() - timedelta(days=3))
        minutes, capped = self.a.stop_timer()
        self.assertTrue(capped)
        self.assertEqual(minutes, Task.TIMER_MAX_MINUTES)

    def test_short_runs(self):
        now = timezone.now()
        self.a.start_timer(now=now - timedelta(seconds=10))
        self.assertEqual(self.a.stop_timer(now=now)[0], 0)
        self.a.start_timer(now=now - timedelta(seconds=40))
        self.assertEqual(self.a.stop_timer(now=now)[0], 1)

    def test_completing_the_task_stops_the_stopwatch(self):
        self.toggle(self.a)
        Task.objects.filter(pk=self.a.pk).update(timer_started_at=timezone.now() - timedelta(minutes=5))
        self.client.post(reverse("Manager:complete_task", args=[self.a.pk]))
        self.a.refresh_from_db()
        self.assertTrue(self.a.finished)
        self.assertFalse(self.a.timer_running)
        self.assertEqual(self.a.spent_minutes, 5)

    def test_returns_to_the_page_it_came_from_but_never_off_site(self):
        resp = self.toggle(self.a, next="/dashboard/?sort=priority")
        self.assertRedirects(resp, "/dashboard/?sort=priority", fetch_redirect_response=False)
        resp = self.toggle(self.a, next="https://evil.example/")
        self.assertRedirects(resp, reverse("Manager:task_detail", args=[self.a.pk]), fetch_redirect_response=False)

    def test_other_users_and_get_requests_are_refused(self):
        self.assertEqual(self.client.get(reverse("Manager:task_timer", args=[self.a.pk])).status_code, 405)
        other = CustomUser.objects.create_user(email="clock2@example.test", password="Xy!12345abc")
        self.client.force_login(other)
        self.assertEqual(self.toggle(self.a).status_code, 404)

    def test_dashboard_clock_is_a_button(self):
        html = self.client.get(reverse("Manager:dashboard")).content.decode()
        self.assertIn(reverse("Manager:task_timer", args=[self.a.pk]), html)   # chip (has an estimate)
        self.assertIn(reverse("Manager:task_timer", args=[self.b.pk]), html)   # stopwatch icon
        self.assertIn("task-timer.js", html)


@FAST_HASHER
class SubtaskListTests(TestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(email="nest@example.test", password="Xy!12345abc")
        self.client.force_login(self.user)
        now = timezone.now()
        self.parent = Task.objects.create(user=self.user, title="Parent", due_date=now + timedelta(days=3))
        Task.objects.create(user=self.user, title="Other", due_date=now + timedelta(days=2))
        Task.objects.create(user=self.user, title="Child", due_date=now + timedelta(days=1), parent_task=self.parent)

    def test_subtasks_follow_their_parent(self):
        tasks = self.client.get(reverse("Manager:dashboard")).context["tasks"]
        self.assertEqual([(t.title, t.depth) for t in tasks], [("Other", 0), ("Parent", 0), ("Child", 1)])
        parent = tasks[1]
        self.assertEqual((parent.sub_total, parent.sub_done), (1, 0))

    def test_a_subtask_whose_parent_is_filtered_out_still_shows(self):
        tasks = self.client.get(reverse("Manager:dashboard") + "?q=child").context["tasks"]
        self.assertEqual([(t.title, t.depth) for t in tasks], [("Child", 0)])
        self.assertContains(self.client.get(reverse("Manager:dashboard") + "?q=child"), "Subtask of Parent")


@FAST_HASHER
class ConfirmDialogTests(TestCase):
    """Every delete (and other risky action) asks with the styled dialog, not the browser's plain box."""

    def setUp(self):
        self.admin = CustomUser.objects.create_superuser(email="boss2@example.test", password="Xy!12345abc")
        self.member = CustomUser.objects.create_user(email="m2@example.test", password="Xy!12345abc")
        self.client.force_login(self.admin)
        due = timezone.now() + timedelta(days=1)
        self.task = Task.objects.create(user=self.admin, title="Task to delete", due_date=due, spent_minutes=5)
        Tag.objects.create(user=self.admin, name="home", color="#22c55e")
        Goal.objects.create(user=self.admin, title="Goal to delete")
        rec = RecurringTasks.objects.create(user=self.admin, title="Weekly", repeat_cycle="weekly",
                                            next_occurrence=due, last_occurrence=due)
        self.task.recurring_series = rec
        self.task.save()
        Announcement.objects.create(message="Hi", created_by=self.admin)

    def test_no_plain_confirm_boxes_left(self):
        urls = [reverse("Manager:dashboard"), reverse("Manager:goallist"), reverse("Manager:profile"),
                reverse("Manager:task_detail", args=[self.task.pk]), reverse("Manager:control_panel"),
                reverse("Manager:admin_user_detail", args=[self.member.pk]),
                reverse("Manager:recurring_edit", args=[self.task.recurring_series_id])]
        for url in urls:
            html = self.client.get(url).content.decode()
            self.assertNotIn("return confirm(", html, url)
            self.assertIn("confirm-dialog.js", html, url)
            self.assertIn("data-confirm=", html, url)

    def test_delete_buttons_name_what_is_deleted(self):
        html = self.client.get(reverse("Manager:dashboard")).content.decode()
        self.assertIn('data-confirm-item="Task to delete"', html)
        self.assertIn('data-confirm-item="#home"', html)
        self.assertIn('data-confirm-item="Weekly"', html)
        html = self.client.get(reverse("Manager:goallist")).content.decode()
        self.assertIn('data-confirm-item="Goal to delete', html)
        html = self.client.get(reverse("Manager:admin_user_detail", args=[self.member.pk])).content.decode()
        self.assertIn('data-confirm-title="Delete this user?"', html)


class DarkControlsTests(TestCase):
    """Dropdown lists and date picker icons are readable on the dark pages."""

    def test_pages_use_dark_form_controls(self):
        user = CustomUser.objects.create_user(email="dark@example.test", password="Xy!12345abc")
        # The home page has no form controls; its own stylesheet sets the dark color scheme.
        self.assertContains(self.client.get(reverse("web:home")), "web/css/home.css")
        from django.contrib.staticfiles import finders
        self.assertIn("color-scheme: dark", open(finders.find("web/css/home.css"), encoding="utf-8").read())
        for url in (reverse("Manager:login"), reverse("Manager:register"), reverse("Manager:password_reset")):
            self.assertContains(self.client.get(url), "dark-controls.css")
        self.client.force_login(user)
        task = Task.objects.create(user=user, title="T", due_date=timezone.now() + timedelta(days=1))
        for url in (reverse("Manager:dashboard"), reverse("Manager:goal_create"), reverse("Manager:goallist"),
                    reverse("Manager:profile"), reverse("Manager:task_detail", args=[task.pk]),
                    reverse("Manager:recurring_create", args=[task.pk]), reverse("Manager:leader-board")):
            self.assertContains(self.client.get(url), "dark-controls.css", msg_prefix=url)

    def test_picker_icons_use_the_free_solid_style(self):
        from django.contrib.staticfiles import finders
        js = open(finders.find("Manager/js/datetime-picker.js"), encoding="utf-8").read()
        self.assertNotIn('dtp-ico"><i class="far', js)


@FAST_HASHER
class ResponsiveLayoutTests(TestCase):
    """Guards for the phone / tablet layout fixes (the layouts themselves were checked in a browser)."""

    @staticmethod
    def css(path):
        from django.contrib.staticfiles import finders
        with open(finders.find(path), encoding="utf-8") as fh:
            return fh.read()

    def test_sidebar_pages_load_the_phone_stylesheet_after_their_own_styles(self):
        user = CustomUser.objects.create_user(email="phone@example.test", password="Xy!12345abc")
        self.client.force_login(user)
        task = Task.objects.create(user=user, title="T", due_date=timezone.now() + timedelta(days=1))
        for url in (reverse("Manager:dashboard"), reverse("Manager:goallist"), reverse("Manager:goal_create"),
                    reverse("Manager:recurring_create", args=[task.pk])):
            html = self.client.get(url).content.decode()
            self.assertIn("app-mobile.css", html, url)
            # linked after the page's own <style>, so its rules win on small screens
            self.assertGreater(html.index("app-mobile.css"), html.rindex("</style>", 0, html.index("</head>")), url)

    def test_home_page_phone_rules_come_after_the_rules_they_change(self):
        css = self.css("web/css/base.css")
        base = css.index(".features-grid {")
        self.assertGreater(css.index(".features-grid { grid-template-columns: 1fr;"), base)
        self.assertGreater(css.index(".features-grid { grid-template-columns: repeat(2, 1fr); }"), base)

    def test_public_header_stays_on_one_row(self):
        css = self.css("web/css/base.css")
        self.assertNotIn("flex-wrap: wrap;\n        gap: 12px;\n        justify-content: center;", css)

    def test_leaderboard_has_phone_rules(self):
        user = CustomUser.objects.create_user(email="lbp@example.test", password="Xy!12345abc")
        self.client.force_login(user)
        html = self.client.get(reverse("Manager:leader-board")).content.decode()
        self.assertIn("@media (max-width: 640px)", html)

    def test_no_grid_column_is_wider_than_a_phone(self):
        import re, pathlib
        from django.conf import settings
        root = pathlib.Path(settings.BASE_DIR)
        files = list((root / "Manager/templates/Manager").glob("*.html")) + list((root / "static/Manager/css").glob("*.css")) \
            + [root / "static/web/css/base.css"]
        for f in files:
            for m in re.finditer(r"minmax\((\d+)px", f.read_text(encoding="utf-8")):
                self.assertLessEqual(int(m.group(1)), 240, f"{f.name}: minmax({m.group(1)}px …) is wider than a small phone")


@FAST_HASHER
class SmallScreenFixTests(TestCase):
    """Second round of phone fixes: sideways phones, pop-ups, long names, achievements collapse."""

    @staticmethod
    def static_text(path):
        from django.contrib.staticfiles import finders
        with open(finders.find(path), encoding="utf-8") as fh:
            return fh.read()

    def setUp(self):
        self.user = CustomUser.objects.create_user(email="small@example.test", password="Xy!12345abc")
        self.client.force_login(self.user)

    def test_short_screens_get_the_top_bar(self):
        self.assertIn("@media (max-width: 768px), (max-height: 500px)", self.static_text("Manager/css/app-mobile.css"))
        html = self.client.get(reverse("Manager:profile")).content.decode()
        self.assertIn("@media (max-width: 700px), (max-height: 500px)", html)

    def test_pop_ups_never_taller_than_the_screen(self):
        self.assertIn(".dtp-pop { max-height: calc(100vh - 24px)", self.static_text("Manager/css/datetime-picker.css"))
        self.assertIn(".tm-card { max-height: calc(100vh - 24px)", self.static_text("Manager/css/tour.css"))
        self.assertIn(".ach-unlock-card { max-height: calc(100vh - 24px)", self.static_text("Manager/css/achievements.css"))
        self.assertIn("max-height:calc(100vh - 32px)", self.static_text("Manager/js/confirm-dialog.js"))
        self.assertIn("always fully on screen", self.static_text("Manager/js/datetime-picker.js"))

    def test_locked_achievements_stay_collapsed(self):
        # The settings note used to share the "locked" class with locked achievements,
        # which made every locked achievement ignore "Show all".
        html = self.client.get(reverse("Manager:profile")).content.decode()
        self.assertNotRegex(html, r"\n\s*\.locked \{")
        self.assertNotIn('<div class="locked">', html)

    def test_long_words_wrap(self):
        self.user.username = "A" * 60
        self.user.save()
        html = self.client.get(reverse("Manager:profile")).content.decode()
        self.assertIn("overflow-wrap: anywhere", html)
        self.assertIn("overflow-wrap: anywhere", self.static_text("Manager/css/app-mobile.css"))
        self.assertIn("overflow-wrap: anywhere", self.static_text("Manager/css/detail.css"))

    def test_tour_texts_work_on_phones(self):
        js = self.static_text("Manager/js/tour.js")
        self.assertNotIn("at the bottom of the sidebar open this page", js)
        self.assertIn("top-right on a phone", js)
        self.assertIn("tm-sheet", js)


# ---------- Real SMTP delivery (a tiny local mail server, no internet needed) ----------
import socketserver
import threading


class _FakeSMTPHandler(socketserver.StreamRequestHandler):
    """Just enough SMTP for Python's smtplib: stores every message it receives."""

    def reply(self, line):
        self.wfile.write((line + "\r\n").encode())

    def handle(self):
        self.reply("220 fake-smtp ready")
        mail_from, rcpts = None, []
        while True:
            raw = self.rfile.readline()
            if not raw:
                return
            line = raw.decode("utf-8", "replace").rstrip("\r\n")
            cmd = line[:4].upper()
            if cmd in ("EHLO", "HELO"):
                self.reply("250-fake-smtp" if cmd == "EHLO" else "250 fake-smtp")
                if cmd == "EHLO":
                    self.reply("250-AUTH PLAIN LOGIN")
                    self.reply("250 8BITMIME")
            elif cmd == "AUTH":
                if self.server.reject_login:
                    self.reply("535 5.7.8 Username and Password not accepted")
                else:
                    self.server.logins.append(line)
                    self.reply("235 2.7.0 Accepted")
            elif cmd == "MAIL":
                mail_from, rcpts = line, []
                self.reply("250 OK")
            elif cmd == "RCPT":
                rcpts.append(line.split(":", 1)[1].strip().strip("<>"))
                self.reply("250 OK")
            elif cmd == "DATA":
                self.reply("354 End data with <CR><LF>.<CR><LF>")
                data = []
                while True:
                    part = self.rfile.readline()
                    if part in (b".\r\n", b".\n", b""):
                        break
                    data.append(part)
                self.server.messages.append({"from": mail_from, "to": rcpts, "data": b"".join(data)})
                self.reply("250 OK queued")
            elif cmd == "QUIT":
                self.reply("221 Bye")
                return
            else:
                self.reply("250 OK")


class FakeSMTPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, reject_login=False):
        super().__init__(("127.0.0.1", 0), _FakeSMTPHandler)
        self.messages, self.logins, self.reject_login = [], [], reject_login
        self.thread = threading.Thread(target=self.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.shutdown()
        self.server_close()

    @property
    def port(self):
        return self.server_address[1]

    def parsed(self, i=0):
        import email
        from email import policy
        return email.message_from_bytes(self.messages[i]["data"], policy=policy.default)


@FAST_HASHER
class RealEmailDeliveryTests(TestCase):
    """The reset email really travels over SMTP: login, sender, both versions, and a working link."""

    def smtp_settings(self, port, **extra):
        return override_settings(
            EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
            EMAIL_HOST="127.0.0.1", EMAIL_PORT=port, EMAIL_USE_TLS=False, EMAIL_USE_SSL=False,
            EMAIL_HOST_USER="sender@example.test", EMAIL_HOST_PASSWORD="app-password", EMAIL_TIMEOUT=5,
            DEFAULT_FROM_EMAIL="TaskMaster <sender@example.test>", **extra)

    def setUp(self):
        self.user = CustomUser.objects.create_user(email="reset-me@example.test", password="Xy!12345abc")

    def test_reset_email_is_delivered_and_its_link_works(self):
        import re
        with FakeSMTPServer() as smtp, self.smtp_settings(smtp.port):
            resp = self.client.post(reverse("Manager:password_reset"), {"email": "reset-me@example.test"})
            self.assertRedirects(resp, reverse("Manager:password_reset_done"))
            self.assertEqual(len(smtp.messages), 1)
            self.assertEqual(len(smtp.logins), 1)                      # logged in to the mail account
            self.assertEqual(smtp.messages[0]["to"], ["reset-me@example.test"])
            msg = smtp.parsed()
            self.assertEqual(msg["Subject"], "Reset your TaskMaster password")
            self.assertIn("sender@example.test", msg["From"])
            plain = msg.get_body(("plain",)).get_content()
            html = msg.get_body(("html",)).get_content()
            self.assertIn("Choose a new password", html)
            link = re.search(r"https?://[^/\s]+(/dashboard/password-reset/\S+?/)\s", plain).group(1)
            self.assertIn(link, html)
        page = self.client.get(link, follow=True)
        self.assertTrue(page.context["validlink"])
        self.client.post(page.redirect_chain[-1][0], {"new_password1": "Nw!98765xyz", "new_password2": "Nw!98765xyz"})
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Nw!98765xyz"))

    def test_a_broken_mail_setup_is_reported_not_hidden(self):
        with FakeSMTPServer(reject_login=True) as smtp, self.smtp_settings(smtp.port), \
                self.assertLogs("Manager.email", level="ERROR"):
            resp = self.client.post(reverse("Manager:password_reset"), {"email": "reset-me@example.test"})
        self.assertEqual(resp.status_code, 200)                         # stays on the form, no "check your email"
        self.assertContains(resp, "couldn&#x27;t send the email right now")

    def test_no_server_listening_is_reported_too(self):
        import socket
        s = socket.socket(); s.bind(("127.0.0.1", 0)); free_port = s.getsockname()[1]; s.close()
        with self.smtp_settings(free_port), self.assertLogs("Manager.email", level="ERROR"):
            resp = self.client.post(reverse("Manager:password_reset"), {"email": "reset-me@example.test"})
        self.assertContains(resp, "couldn&#x27;t send the email right now")

    def test_unknown_address_sends_nothing_and_looks_normal(self):
        with FakeSMTPServer() as smtp, self.smtp_settings(smtp.port):
            resp = self.client.post(reverse("Manager:password_reset"), {"email": "nobody@example.test"})
            self.assertRedirects(resp, reverse("Manager:password_reset_done"))
            self.assertEqual(smtp.messages, [])

    def test_send_test_email_command(self):
        from io import StringIO
        from django.core.management import call_command
        from django.core.management.base import CommandError
        with FakeSMTPServer() as smtp, self.smtp_settings(smtp.port):
            out = StringIO()
            call_command("send_test_email", "check@example.test", stdout=out)
            self.assertIn("Sent!", out.getvalue())
            self.assertIn("Password set : yes", out.getvalue())
            self.assertNotIn("app-password", out.getvalue())             # never prints the password
            self.assertEqual(smtp.messages[0]["to"], ["check@example.test"])
        with FakeSMTPServer(reject_login=True) as smtp, self.smtp_settings(smtp.port):
            with self.assertRaisesMessage(CommandError, "app password"):
                call_command("send_test_email", "check@example.test", stdout=StringIO())
        with self.assertRaisesMessage(CommandError, "not a valid email"):
            call_command("send_test_email", "not-an-email", stdout=StringIO())


# ---------- Precise reminder & time zone tests ----------
from zoneinfo import ZoneInfo


def at(zone, *args):
    """An exact moment on a given clock, e.g. at("Asia/Tehran", 2030, 3, 1, 21, 1)."""
    return datetime(*args, tzinfo=ZoneInfo(zone))


@FAST_HASHER
@override_settings(SESSION_COOKIE_AGE=20 * 365 * 24 * 3600)   # tests move the clock to 2030
class UserClockTests(TestCase):
    """The times a user types are read on THEIR clock (browser time zone), to the minute."""

    def setUp(self):
        self.user = CustomUser.objects.create_user(email="clock@example.test", password="Xy!12345abc")
        self.client.force_login(self.user)

    def post_task(self, zone, due, **extra):
        self.client.cookies["tm_tz"] = zone
        data = {"title": f"In {zone}", "priority": "3", "description": "", "due_date": due,
                "reminder": "none", "reminder_date": ""}
        data.update(extra)
        return self.client.post(reverse("Manager:dashboard"), data)

    def test_typed_time_is_the_users_clock(self):
        # 9:01 PM typed in Tehran (UTC+3:30) is 17:31 UTC — not 21:01 UTC as before.
        self.post_task("Asia/Tehran", "2030-03-01T21:01")
        task = Task.objects.get()
        self.assertEqual(task.due_date, at("Asia/Tehran", 2030, 3, 1, 21, 1))
        self.assertEqual(task.due_date, at("UTC", 2030, 3, 1, 17, 31))
        self.user.refresh_from_db()
        self.assertEqual(self.user.timezone, "Asia/Tehran")     # remembered for background reminders

    def test_same_typed_time_in_other_zones(self):
        self.post_task("America/New_York", "2030-01-15T09:00")   # winter: UTC-5
        self.post_task("America/New_York", "2030-07-15T09:00")   # summer (daylight saving): UTC-4
        self.post_task("Asia/Tokyo", "2030-01-15T09:00")         # UTC+9
        due = {t.due_date for t in Task.objects.all()}
        self.assertEqual(due, {at("UTC", 2030, 1, 15, 14, 0), at("UTC", 2030, 7, 15, 13, 0), at("UTC", 2030, 1, 15, 0, 0)})

    def test_page_shows_the_time_that_was_typed(self):
        self.post_task("Asia/Tehran", "2030-03-01T21:01")
        task = Task.objects.get()
        html = self.client.get(reverse("Manager:task_detail", args=[task.pk])).content.decode()
        self.assertIn("9:01 PM", html)
        edit = self.client.get(reverse("Manager:dashboard") + f"?edit={task.pk}").content.decode()
        self.assertIn('value="2030-03-01T21:01"', edit)        # the edit form shows it back unchanged

    def test_url_encoded_cookie_works(self):
        # Some browsers send the slash encoded: "Asia%2FTehran".
        self.post_task("Asia%2FTehran", "2030-03-01T21:01")
        self.assertEqual(Task.objects.get().due_date, at("Asia/Tehran", 2030, 3, 1, 21, 1))

    def test_bad_cookie_is_ignored(self):
        self.post_task("Not/A_Zone", "2030-03-01T21:01")
        self.assertEqual(Task.objects.get().due_date, at("UTC", 2030, 3, 1, 21, 1))
        self.user.refresh_from_db()
        self.assertEqual(self.user.timezone, "")

    def test_known_zone_is_used_on_a_new_device_without_the_cookie(self):
        self.user.timezone = "Asia/Tehran"
        self.user.save()
        self.client.cookies.pop("tm_tz", None)
        self.client.post(reverse("Manager:dashboard"), {"title": "x", "priority": "3", "description": "",
                                                        "due_date": "2030-03-01T21:01", "reminder": "none", "reminder_date": ""})
        self.assertEqual(Task.objects.get().due_date, at("Asia/Tehran", 2030, 3, 1, 21, 1))

    def test_today_filter_uses_the_users_calendar(self):
        # 22:00 UTC on Dec 1 is already 01:30 on Dec 2 in Tehran.
        now = at("UTC", 2030, 12, 1, 22, 0)
        Task.objects.create(user=self.user, title="Morning of Dec 2", due_date=at("Asia/Tehran", 2030, 12, 2, 10, 0))
        Task.objects.create(user=self.user, title="Evening of Dec 1", due_date=at("Asia/Tehran", 2030, 12, 1, 20, 0))
        self.client.cookies["tm_tz"] = "Asia/Tehran"
        with mock.patch("django.utils.timezone.now", return_value=now):
            tasks = self.client.get(reverse("Manager:dashboard") + "?date_filter=today").context["tasks"]
        self.assertEqual([t.title for t in tasks], ["Morning of Dec 2"])


@FAST_HASHER
@override_settings(SESSION_COOKIE_AGE=20 * 365 * 24 * 3600)   # tests move the clock to 2030
class OverdueToTheSecondTests(TestCase):
    """A task becomes overdue exactly when its due time passes — not a minute or an hour off."""

    def setUp(self):
        self.user = CustomUser.objects.create_user(email="late@example.test", password="Xy!12345abc")
        self.client.force_login(self.user)
        self.client.cookies["tm_tz"] = "Asia/Tehran"
        self.due = at("Asia/Tehran", 2030, 3, 1, 21, 1)
        self.task = Task.objects.create(user=self.user, title="Pay bills", due_date=self.due)

    def overdue_count(self, now):
        with mock.patch("django.utils.timezone.now", return_value=now):
            resp = self.client.get(reverse("Manager:dashboard"))
            detail = self.client.get(reverse("Manager:task_detail", args=[self.task.pk])).content.decode()
        return resp.context["overdue_tasks"], "Overdue" in detail

    def test_one_second_before_and_after(self):
        self.assertEqual(self.overdue_count(self.due - timedelta(seconds=1)), (0, False))
        self.assertEqual(self.overdue_count(self.due + timedelta(seconds=1)), (1, True))

    def test_not_overdue_at_the_same_clock_time_in_utc(self):
        # Before the fix, 21:01 was read as UTC, so at 21:00 Tehran time it was still 3.5 h away
        # and only became overdue at 00:31. Now 21:02 Tehran time is already overdue.
        self.assertEqual(self.overdue_count(at("Asia/Tehran", 2030, 3, 1, 21, 2)), (1, True))


@FAST_HASHER
@PUSH_KEYS
@override_settings(SESSION_COOKIE_AGE=20 * 365 * 24 * 3600)   # tests move the clock to 2030
class ReminderPrecisionTests(TestCase):
    """Every reminder option fires at exactly the right moment, never early, never twice."""

    def setUp(self):
        self.user = CustomUser.objects.create_user(email="rp@example.test", password="Xy!12345abc", )
        self.user.timezone = "Asia/Tehran"
        self.user.save()
        fake_sub(self.user)
        self.due = at("Asia/Tehran", 2030, 3, 1, 21, 1)

    def make(self, **kw):
        return Task.objects.create(user=self.user, title="T", due_date=self.due, reminder_enabled=True, **kw)

    @mock.patch("Manager.push.webpush")
    def test_every_preset_fires_at_its_exact_second(self, webpush):
        from .reminder_check import check_and_send_reminders
        cases = [("on_time", None, self.due)] + [
            ("before", m, self.due - timedelta(minutes=m)) for m in (5, 10, 15, 30, 60, 120, 1440, 2880, 10080)]
        for kind, minutes, expected in cases:
            Task.objects.all().delete()
            webpush.reset_mock()
            kw = {"reminder_type": kind}
            if minutes:
                kw["reminder_offset_minutes"] = minutes
            task = self.make(**kw)
            self.assertEqual(task.reminder_at, expected, (kind, minutes))
            self.assertEqual(check_and_send_reminders(expected - timedelta(seconds=1)), (0, 0), (kind, minutes))
            self.assertEqual(check_and_send_reminders(expected), (1, 1), (kind, minutes))
            self.assertEqual(check_and_send_reminders(expected + timedelta(minutes=5)), (0, 0))   # never twice
            self.assertEqual(webpush.call_count, 1)

    @mock.patch("Manager.push.webpush")
    def test_custom_time_and_form_presets(self, webpush):
        from .reminder_check import check_and_send_reminders
        self.client.force_login(self.user)
        self.client.cookies["tm_tz"] = "Asia/Tehran"
        with mock.patch("django.utils.timezone.now", return_value=at("UTC", 2030, 1, 1)):
            self.client.post(reverse("Manager:dashboard"), {
                "title": "Custom", "priority": "3", "description": "", "due_date": "2030-03-01T21:01",
                "reminder": "custom", "reminder_date": "2030-03-01T08:15"})
            self.client.post(reverse("Manager:dashboard"), {
                "title": "Hour", "priority": "3", "description": "", "due_date": "2030-03-01T21:01",
                "reminder": "60", "reminder_date": ""})
        custom, hour = Task.objects.get(title="Custom"), Task.objects.get(title="Hour")
        self.assertEqual(custom.reminder_at, at("Asia/Tehran", 2030, 3, 1, 8, 15))
        self.assertEqual(hour.reminder_at, at("Asia/Tehran", 2030, 3, 1, 20, 1))
        self.assertEqual(check_and_send_reminders(at("Asia/Tehran", 2030, 3, 1, 8, 14, 59)), (0, 0))
        self.assertEqual(check_and_send_reminders(at("Asia/Tehran", 2030, 3, 1, 8, 15)), (1, 1))

    @mock.patch("Manager.push.webpush")
    def test_changing_the_due_time_moves_the_reminder_and_resends(self, webpush):
        from .reminder_check import check_and_send_reminders
        task = self.make(reminder_type="before", reminder_offset_minutes=30)
        check_and_send_reminders(task.reminder_at)
        task.refresh_from_db()
        self.assertTrue(task.reminder_sent)
        task.due_date = self.due + timedelta(days=1)
        task.save()
        self.assertFalse(task.reminder_sent)
        self.assertEqual(task.reminder_at, self.due + timedelta(days=1, minutes=-30))

    @mock.patch("Manager.push.webpush")
    def test_wording_uses_the_owners_clock(self, webpush):
        from .reminder_check import reminder_text
        task = self.make(reminder_type="before", reminder_offset_minutes=2880)
        text = reminder_text(task, now=self.due - timedelta(days=3))
        self.assertIn("21:01", text)       # Tehran time, not 17:31 UTC
        self.assertEqual(reminder_text(task, now=self.due - timedelta(minutes=30)).split(" · ")[0], "Due in 30 minutes")
        self.assertEqual(reminder_text(task, now=self.due - timedelta(minutes=90)).split(" · ")[0], "Due in 1 hour 30 min")
        self.assertEqual(reminder_text(task, now=self.due).split(" · ")[0], "Due now")

    @mock.patch("Manager.push.webpush")
    def test_no_reminder_for_finished_or_banned(self, webpush):
        from .reminder_check import check_and_send_reminders
        self.make(reminder_type="on_time", finished=True)
        self.assertEqual(check_and_send_reminders(self.due), (0, 0))
        self.user.is_active = False
        self.user.save()
        self.make(reminder_type="on_time")
        self.assertEqual(check_and_send_reminders(self.due), (0, 0))


@FAST_HASHER
@PUSH_KEYS
class ReminderReliabilityTests(TestCase):
    """Reminders are retried after temporary failures and fall back to email."""

    def setUp(self):
        self.user = CustomUser.objects.create_user(email="rr@example.test", password="Xy!12345abc")
        self.due = at("UTC", 2030, 3, 1, 12, 0)
        self.task = Task.objects.create(user=self.user, title="Dentist", due_date=self.due,
                                        reminder_enabled=True, reminder_type="on_time")

    @mock.patch("Manager.push.webpush")
    def test_temporary_failure_is_retried_until_it_works(self, webpush):
        from pywebpush import WebPushException
        from .reminder_check import check_and_send_reminders, seconds_until_next_reminder
        fake_sub(self.user)
        webpush.side_effect = WebPushException("busy", response=mock.Mock(status_code=503))
        self.assertEqual(check_and_send_reminders(self.due), (0, 0))
        self.task.refresh_from_db()
        self.assertFalse(self.task.reminder_sent)
        self.assertEqual(self.task.reminder_next_try, self.due + timedelta(minutes=1))
        self.assertEqual(seconds_until_next_reminder(self.due), 60)
        self.assertEqual(check_and_send_reminders(self.due + timedelta(seconds=30)), (0, 0))   # waits the minute
        webpush.side_effect = None
        self.assertEqual(check_and_send_reminders(self.due + timedelta(minutes=1)), (1, 1))
        self.task.refresh_from_db()
        self.assertTrue(self.task.reminder_sent)
        self.assertIsNone(self.task.reminder_next_try)

    @mock.patch("Manager.push.webpush")
    def test_gives_up_after_two_hours(self, webpush):
        from pywebpush import WebPushException
        from .reminder_check import check_and_send_reminders
        fake_sub(self.user)
        webpush.side_effect = WebPushException("busy", response=mock.Mock(status_code=503))
        check_and_send_reminders(self.due + timedelta(hours=2, seconds=1))
        self.task.refresh_from_db()
        self.assertTrue(self.task.reminder_sent)
        self.assertIsNone(self.task.reminder_next_try)

    @override_settings(REMINDER_EMAILS=True, SITE_URL="https://taskmaster.example")
    @mock.patch("Manager.push.webpush")
    def test_no_device_means_email(self, webpush):
        from django.core import mail
        from .reminder_check import check_and_send_reminders
        self.assertEqual(check_and_send_reminders(self.due), (1, 0))
        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.to, ["rr@example.test"])
        self.assertEqual(email.subject, "⏰ Reminder: Dentist")
        self.assertIn(f"https://taskmaster.example/dashboard/task_detail/{self.task.pk}/", email.body)
        self.assertIn("Open the task", email.alternatives[0][0])
        webpush.assert_not_called()

    @override_settings(REMINDER_EMAILS=True)
    @mock.patch("Manager.push.webpush")
    def test_all_devices_fail_then_email(self, webpush):
        from pywebpush import WebPushException
        from django.core import mail
        from .reminder_check import check_and_send_reminders
        fake_sub(self.user)
        webpush.side_effect = WebPushException("busy", response=mock.Mock(status_code=500))
        self.assertEqual(check_and_send_reminders(self.due), (1, 0))
        self.assertEqual(len(mail.outbox), 1)

    @override_settings(REMINDER_EMAILS=True)
    @mock.patch("Manager.push.webpush")
    def test_device_works_so_no_email(self, webpush):
        from django.core import mail
        from .reminder_check import check_and_send_reminders
        fake_sub(self.user)
        self.assertEqual(check_and_send_reminders(self.due), (1, 1))
        self.assertEqual(mail.outbox, [])

    @override_settings(REMINDER_EMAILS=True)
    @mock.patch("Manager.push.webpush")
    def test_user_turned_email_off(self, webpush):
        from django.core import mail
        from .reminder_check import check_and_send_reminders
        self.user.email_reminders = False
        self.user.save()
        self.assertEqual(check_and_send_reminders(self.due), (0, 0))
        self.assertEqual(mail.outbox, [])

    @override_settings(REMINDER_EMAILS=True)
    @mock.patch("Manager.push.webpush")
    def test_email_failure_is_retried(self, webpush):
        from .reminder_check import check_and_send_reminders
        with mock.patch("Manager.reminder_check.EmailMultiAlternatives.send", side_effect=OSError("no network")), \
                self.assertLogs("Manager.reminder_check", level="ERROR"):
            self.assertEqual(check_and_send_reminders(self.due), (0, 0))
        self.task.refresh_from_db()
        self.assertFalse(self.task.reminder_sent)
        self.assertEqual(self.task.reminder_next_try, self.due + timedelta(minutes=1))

    def test_loop_sleeps_exactly_until_the_next_reminder(self):
        import threading
        from . import reminder_check
        stop = threading.Event()
        waits = []

        def fake_wait(timeout):
            waits.append(timeout)
            stop.set()
            return False

        now = self.due - timedelta(seconds=12)
        with mock.patch("django.utils.timezone.now", return_value=now), \
                mock.patch.object(reminder_check.wake_up, "wait", side_effect=fake_wait):
            reminder_check.run_forever(max_wait=30, stop=stop)
        self.assertAlmostEqual(waits[0], 12.05, places=2)        # not up to 30 s late

    def test_saving_a_reminder_wakes_the_checker(self):
        from .reminder_check import wake_up
        wake_up.clear()
        Task.objects.create(user=self.user, title="New", due_date=self.due, reminder_enabled=True, reminder_type="on_time")
        self.assertTrue(wake_up.is_set())
        wake_up.clear()


@FAST_HASHER
@PUSH_KEYS
class NotificationSettingsUITests(TestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(email="ui@example.test", password="Xy!12345abc")
        self.client.force_login(self.user)

    def test_profile_shows_time_zone_and_email_switch(self):
        self.client.cookies["tm_tz"] = "Asia/Tehran"
        html = self.client.get(reverse("Manager:profile")).content.decode()
        self.assertIn("Asia/Tehran", html)
        self.assertIn('name="email_reminders"', html)
        self.assertIn("push-test-btn", html)                     # the new button styles are loaded

    def test_turning_email_reminders_off_and_on(self):
        self.client.post(reverse("Manager:profile"), {"form": "reminder_email"})
        self.user.refresh_from_db()
        self.assertFalse(self.user.email_reminders)
        self.client.post(reverse("Manager:profile"), {"form": "reminder_email", "email_reminders": "on"})
        self.user.refresh_from_db()
        self.assertTrue(self.user.email_reminders)

    @override_settings(REMINDER_EMAILS=True)
    def test_test_email_button(self):
        from django.core import mail
        resp = self.client.post(reverse("Manager:push_test_email"))
        self.assertEqual(resp.json(), {"ok": True, "to": "ui@example.test"})
        self.assertEqual(mail.outbox[0].to, ["ui@example.test"])

    @override_settings(REMINDER_EMAILS=False)
    def test_test_email_button_without_mail_setup(self):
        resp = self.client.post(reverse("Manager:push_test_email"))
        self.assertEqual(resp.status_code, 503)

    def test_new_test_button_markup(self):
        from django.contrib.staticfiles import finders
        js = open(finders.find("Manager/js/push.js"), encoding="utf-8").read()
        for part in ("Send a test notification", "is-sending", "Delivered to", "Nothing arrived"):
            self.assertIn(part, js)


@FAST_HASHER
class SlowNetworkTests(TestCase):
    """Pages must work even when Google Fonts / the icon CDN are slow or blocked."""

    def pages(self):
        import re
        user = CustomUser.objects.create_user(email="net@example.test", password="Xy!12345abc")
        task = Task.objects.create(user=user, title="T", due_date=timezone.now() + timedelta(days=1))
        anon = [reverse("web:home"), reverse("Manager:login"), reverse("Manager:register"), reverse("Manager:password_reset")]
        for url in anon:
            yield url, self.client.get(url).content.decode()
        self.client.force_login(user)
        for url in (reverse("Manager:dashboard"), reverse("Manager:goallist"), reverse("Manager:goal_create"),
                    reverse("Manager:task_detail", args=[task.pk]), reverse("Manager:recurring_create", args=[task.pk]),
                    reverse("Manager:leader-board"), reverse("Manager:profile")):
            yield url, self.client.get(url).content.decode()

    def test_external_stylesheets_never_block_the_page(self):
        import re
        for url, html in self.pages():
            head = html.split("</head>")[0]
            for tag in re.findall(r"<link[^>]+(?:fonts\.googleapis\.com/css|cdnjs\.cloudflare\.com)[^>]*>", head):
                self.assertIn('media="print"', tag, url)
                self.assertIn("this.media='all'", tag, url)

    def test_head_scripts_come_before_any_stylesheet(self):
        import re
        for url, html in self.pages():
            head = html.split("</head>")[0]
            first_sheet = re.search(r'<link[^>]+rel="stylesheet"', head)
            for m in re.finditer(r'<script(?![^>]*\b(?:defer|async)\b)[^>]*\bsrc=', head):
                self.assertLess(m.start(), first_sheet.start(), f"{url}: a blocking script comes after a stylesheet")

    def test_reset_email_texts_agree_on_expiry(self):
        from django.template import loader
        txt = loader.get_template("registrations/password_reset_email.txt").template.source
        html = loader.get_template("registrations/password_reset_email.html").template.source
        self.assertIn("3 days", txt)
        self.assertIn("3 days", html)


class SiteBasicsTests(TestCase):
    """Friendly error pages, private files kept out of git, and links in emails."""

    def test_private_files_stay_out_of_git(self):
        from django.conf import settings
        ignore = (settings.BASE_DIR / ".gitignore").read_text(encoding="utf-8")
        for name in ("email_settings.json", "vapid_keys.json", "*.sqlite3"):
            self.assertIn(name, ignore)

    @override_settings(DEBUG=False)
    def test_friendly_404_page(self):
        resp = self.client.get("/no-such-page/")
        self.assertEqual(resp.status_code, 404)
        self.assertContains(resp, "This page doesn", status_code=404)
        self.assertNotContains(resp, "Traceback", status_code=404)

    def test_500_page_renders_without_context(self):
        from django.template import loader
        html = loader.get_template("500.html").render({})
        self.assertIn("something went wrong", html.lower())

    def test_reminder_emails_use_the_site_address(self):
        from .reminder_check import site_url
        with override_settings(SITE_URL="https://taskmaster.example"):
            self.assertEqual(site_url(), "https://taskmaster.example")


class LocalIconsTests(TestCase):
    """Icons are served by TaskMaster itself once installed, instead of the often-blocked CDN."""

    def test_pages_use_the_local_icons_when_installed(self):
        from .templatetags import static_version as sv
        with mock.patch.object(sv.finders, "find", side_effect=lambda p, *a, **k: "/x/all.min.css" if p == sv.ICONS_LOCAL else None):
            html = sv.icons_css()
        self.assertIn("/static/vendor/fontawesome/css/all.min.css", html)
        self.assertNotIn("cdnjs", html)
        self.assertNotIn('media="print"', html)          # local file: load normally

    def test_cdn_fallback_never_blocks_the_page(self):
        from .templatetags import static_version as sv
        with mock.patch.object(sv.finders, "find", return_value=None):
            html = sv.icons_css()
        self.assertIn("cdnjs.cloudflare.com", html)
        self.assertIn('media="print"', html)

    def test_every_page_loads_icons_through_the_tag(self):
        import re, pathlib
        from django.conf import settings
        root = pathlib.Path(settings.BASE_DIR)
        for f in list((root / "Manager/templates").rglob("*.html")) + [root / "templates/base.html", root / "templates/admin/base_site.html"]:
            text = f.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"<link[^>]*font-awesome", f.name)

    def test_install_icons_from_a_package(self):
        import io, tempfile, zipfile, pathlib
        from django.core.management import call_command
        css = (b"/*!\n * Font Awesome Free 6.4.2 by @fontawesome\n */.fa-tasks{} "
               b"@font-face{src:url(../webfonts/fa-solid-900.woff2) format('woff2'),url(../webfonts/fa-solid-900.ttf)}")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("fontawesome-free-6.4.2-web/css/all.min.css", css)
            z.writestr("fontawesome-free-6.4.2-web/webfonts/fa-solid-900.woff2", b"wOF2" + b"0" * 50)
            z.writestr("fontawesome-free-6.4.2-web/webfonts/fa-solid-900.ttf", b"\x00\x01\x00\x00" + b"0" * 50)
            z.writestr("fontawesome-free-6.4.2-web/LICENSE.txt", b"Font Awesome Free License")
        with tempfile.TemporaryDirectory() as d, override_settings(BASE_DIR=pathlib.Path(d)), \
                mock.patch("Manager.management.commands.install_icons.fetch", return_value=buf.getvalue()):
            out = io.StringIO()
            call_command("install_icons", stdout=out)
            base = pathlib.Path(d) / "static/vendor/fontawesome"
            self.assertTrue((base / "css/all.min.css").exists())
            self.assertTrue((base / "webfonts/fa-solid-900.woff2").exists())
            self.assertTrue((base / "LICENSE.txt").exists())
            self.assertIn("Installed 4 files", out.getvalue())

    def test_install_icons_rejects_fake_files(self):
        import io, tempfile, pathlib
        from django.core.management import call_command
        from django.core.management.base import CommandError
        with tempfile.TemporaryDirectory() as d, override_settings(BASE_DIR=pathlib.Path(d)), \
                mock.patch("Manager.management.commands.install_icons.fetch", return_value=b"<html>blocked page</html>"):
            with self.assertRaisesMessage(CommandError, "couldn't be downloaded"):
                call_command("install_icons", stdout=io.StringIO())
            self.assertFalse((pathlib.Path(d) / "static/vendor/fontawesome").exists())


class DemoPlayersTests(TestCase):
    """seed_test_users makes demo players with real-sounding English names."""

    def test_seed_uses_english_names(self):
        import io
        from django.core.management import call_command
        call_command("seed_test_users", count=3, stdout=io.StringIO())
        users = CustomUser.objects.filter(email__endswith="@example.test").order_by("date_joined")
        self.assertEqual([(u.username, u.get_full_name()) for u in users],
                         [("emily.carter", "Emily Carter"), ("james.wilson", "James Wilson"), ("olivia.bennett", "Olivia Bennett")])

    def test_rename_older_demo_players_keeps_their_points(self):
        import io
        from django.core.management import call_command
        old = CustomUser.objects.create_user(email="reza@example.test", password="Xy!12345abc", scores=200)
        CustomUser.objects.filter(pk=old.pk).update(username="rezakarimi", first_name="Reza", last_name="Karimi")
        mine = CustomUser.objects.create_user(email="friend@gmail.example", password="Xy!12345abc")
        call_command("seed_test_users", rename=True, stdout=io.StringIO())
        old.refresh_from_db()
        self.assertEqual((old.username, old.email, old.get_full_name(), old.scores),
                         ("michael.turner", "michael.turner@example.test", "Michael Turner", 200))
        mine.refresh_from_db()
        self.assertEqual(mine.email, "friend@gmail.example")      # real accounts are never touched

    def test_refresh_keeps_demo_streaks_going(self):
        import io
        from datetime import timedelta
        from django.core.management import call_command
        from django.utils import timezone
        today = timezone.localdate()
        demo = CustomUser.objects.create_user(email="emily.carter@example.test", password="Xy!12345abc")
        CustomUser.objects.filter(pk=demo.pk).update(current_streak=10, longest_streak=10,
                                                     last_streak_date=today - timedelta(days=5))
        real = CustomUser.objects.create_user(email="friend@gmail.example", password="Xy!12345abc")
        CustomUser.objects.filter(pk=real.pk).update(current_streak=3, last_streak_date=today - timedelta(days=5))
        call_command("seed_test_users", refresh=True, stdout=io.StringIO())
        demo.refresh_from_db(); real.refresh_from_db()
        self.assertEqual((demo.streak, demo.longest_streak, demo.last_streak_date), (15, 15, today))
        self.assertEqual(real.streak, 0)                            # real accounts keep their honest streak
        call_command("seed_test_users", refresh=True, stdout=io.StringIO())
        demo.refresh_from_db()
        self.assertEqual(demo.current_streak, 15)                   # running it again the same day changes nothing


@FAST_HASHER
class BadInputAndPolishTests(TestCase):
    """Odd values typed into the address bar or sent by hand never crash a page."""

    def setUp(self):
        self.user = CustomUser.objects.create_user(email="odd@example.test", password="Xy!12345abc")
        self.client.force_login(self.user)

    def test_dashboard_ignores_non_numeric_ids(self):
        for query in ("tag_filter=abc", "edit=abc", "edit=", "show_form=1&parent=abc", "tag_filter=1%27"):
            with self.subTest(query=query):
                self.assertEqual(self.client.get(f"{reverse('Manager:dashboard')}?{query}").status_code, 200)

    def test_task_post_with_bad_task_id_is_not_found_message(self):
        response = self.client.post(reverse("Manager:dashboard"), {"task_id": "abc", "title": "x"})
        self.assertRedirects(response, reverse("Manager:dashboard"), fetch_redirect_response=False)

    def test_quick_add_trims_and_limits_the_title(self):
        self.client.post(reverse("Manager:dashboard"), {"title": "   "})
        self.assertFalse(Task.objects.filter(user=self.user).exists())     # blank: nothing created
        self.client.post(reverse("Manager:dashboard"), {"title": "  " + "x" * 300})
        self.assertEqual(Task.objects.get(user=self.user).title, "x" * 100)

    def test_push_endpoints_reject_non_object_json(self):
        with override_settings(VAPID_PUBLIC_KEY="pub", VAPID_PRIVATE_KEY="priv"):
            for body in ("[]", '"text"', '{"endpoint": 5, "keys": []}'):
                with self.subTest(body=body):
                    r = self.client.post(reverse("Manager:push_subscribe"), body, content_type="application/json")
                    self.assertEqual(r.status_code, 400)
        r = self.client.post(reverse("Manager:push_unsubscribe"), "[]", content_type="application/json")
        self.assertEqual(r.status_code, 200)

    def test_signup_shows_password_rule_errors_once(self):
        self.client.logout()
        r = self.client.post(reverse("Manager:register"),
                             {"email": "new@example.test", "password1": "short", "password2": "short"})
        form = r.context["form"]
        self.assertTrue(form.errors.get("password1"))
        self.assertNotIn("password2", form.errors)    # the rules are listed under Password only

    def test_signup_still_checks_mismatch(self):
        self.client.logout()
        r = self.client.post(reverse("Manager:register"),
                             {"email": "new@example.test", "password1": "Good!Pass123", "password2": "Good!Pass124"})
        self.assertIn("password2", r.context["form"].errors)

    def test_login_greets_by_name_not_email(self):
        self.client.logout()
        CustomUser.objects.filter(pk=self.user.pk).update(first_name="Odile")
        r = self.client.post(reverse("Manager:login"), {"username": "odd@example.test", "password": "Xy!12345abc"},
                             follow=True)
        text = " ".join(str(m) for m in r.context["messages"])
        self.assertIn("Welcome back to TaskMaster, Odile!", text)
        self.assertNotIn("odd@example.test", text)

    def test_ctrl_hint_is_marked_pointer_only(self):
        html = self.client.get(f"{reverse('Manager:dashboard')}?show_form=1").content.decode()
        self.assertIn('field-help pointer-only">Hold Ctrl', html)


@override_settings(DEBUG=False, ALLOWED_HOSTS=["testserver"])
class ErrorPagesTests(TestCase):
    def test_404_page_uses_the_site_template(self):
        r = self.client.get("/no-such-page/")
        self.assertEqual(r.status_code, 404)
        self.assertTemplateUsed(r, "404.html")


@FAST_HASHER
class SecondAuditTests(TestCase):
    """Fixes from the second full check (after the ember redesign)."""

    def setUp(self):
        self.user = CustomUser.objects.create_user(email="second@example.test", password="Xy!12345abc")

    def test_failed_signup_leaves_no_message_for_the_next_page(self):
        self.client.post(reverse("Manager:register"),
                         {"email": "x@example.test", "password1": "short", "password2": "short"})
        self.client.force_login(self.user)
        r = self.client.get(reverse("Manager:dashboard"))
        self.assertNotIn("Please fix the issues", " ".join(str(m) for m in r.context["messages"]))

    def test_first_task_of_the_day_says_task_not_tasks(self):
        self.client.force_login(self.user)
        task = Task.objects.create(user=self.user, title="T", due_date=timezone.now() + timedelta(days=1))
        r = self.client.post(reverse("Manager:complete_task", args=[task.pk]), follow=True)
        text = " ".join(str(m) for m in r.context["messages"])
        self.assertIn("You have completed 1 task today!", text)

    def test_ago_filter(self):
        from Manager.templatetags.time_tags import ago
        now = timezone.now()
        self.assertEqual(ago(now - timedelta(seconds=20)), "just now")
        self.assertEqual(ago(now - timedelta(minutes=5)), "5\xa0minutes ago")
        self.assertEqual(ago(None), "")

    def test_profile_handle_can_put_email_on_its_own_line(self):
        self.client.force_login(self.user)
        html = self.client.get(reverse("Manager:profile")).content.decode()
        self.assertIn('<span class="handle-email">second@example.test</span>', html)

    def test_dashboard_marks_scrollable_view_tabs(self):
        self.client.force_login(self.user)
        html = self.client.get(reverse("Manager:dashboard")).content.decode()
        self.assertIn("views.classList.toggle('more'", html)

    def test_login_and_signup_scripts_have_no_debug_logging(self):
        from django.contrib.staticfiles import finders
        for name in ("login.js", "signup.js"):
            self.assertNotIn("console.log", open(finders.find(f"Manager/js/{name}"), encoding="utf-8").read())
