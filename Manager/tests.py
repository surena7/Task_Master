from datetime import datetime, timedelta, date
from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import AdminAction, Announcement, CustomUser, Goal, RecurringTasks, Task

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
