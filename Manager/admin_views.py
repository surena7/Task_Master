"""Admin leaderboard: lets superusers see every user, their rank and their activity.

The actions that change users live in control_panel.py."""
from datetime import timedelta

from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db.models import Count, F, IntegerField, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone
from django.views.generic import DetailView, ListView

from .models import AdminAction, CustomUser, Goal, RecurringTasks, Task

# Same order as the public leaderboard: points, then who joined first.
LEADERBOARD_ORDER = ("-scores", "date_joined", "id")


class SuperuserRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Logged-out users go to the login page; logged-in non-superusers get 403 Forbidden."""

    def test_func(self):
        return self.request.user.is_superuser


def rank_map():
    """{user id: leaderboard place} for active users (inactive users have no place)."""
    ids = CustomUser.objects.filter(is_active=True).order_by(*LEADERBOARD_ORDER).values_list("pk", flat=True)
    return {pk: place for place, pk in enumerate(ids, start=1)}


def count_of(model, **filters):
    """A per-user count as a subquery (avoids multiplying rows when joining several tables)."""
    sub = (
        model.objects.filter(user=OuterRef("pk"), **filters)
        .order_by().values("user").annotate(c=Count("pk")).values("c")
    )
    return Coalesce(Subquery(sub, output_field=IntegerField()), Value(0))


class AdminLeaderBoardView(SuperuserRequiredMixin, ListView):
    template_name = "Manager/admin_leaderboard.html"
    context_object_name = "users"
    paginate_by = 25

    SORTS = {
        "rank": ("Rank", ("-is_active", *LEADERBOARD_ORDER)),
        "name": ("Username", ("username", "id")),
        "joined": ("Newest", ("-date_joined", "id")),
        "active": ("Last active", (F("last_active_date").desc(nulls_last=True), *LEADERBOARD_ORDER)),
        "completed": ("Most completed", ("-total_completed_tasks", *LEADERBOARD_ORDER)),
        "tasks": ("Most tasks", ("-task_count", *LEADERBOARD_ORDER)),
        "overdue": ("Most overdue", ("-overdue_count", *LEADERBOARD_ORDER)),
    }
    STATUSES = {
        "all": "All users",
        "active": "Active",
        "inactive": "Banned / inactive",
        "admins": "Superusers",
        "today": "Active today",
    }

    def get_sort(self):
        sort = self.request.GET.get("sort", "rank")
        return sort if sort in self.SORTS else "rank"

    def get_status(self):
        status = self.request.GET.get("status", "all")
        return status if status in self.STATUSES else "all"

    def get_queryset(self):
        now = timezone.now()
        qs = CustomUser.objects.annotate(
            task_count=count_of(Task),
            pending_count=count_of(Task, finished=False),
            overdue_count=count_of(Task, finished=False, due_date__lt=now),
            goal_count=count_of(Goal),
            recurring_count=count_of(RecurringTasks),
        )

        q = self.request.GET.get("q", "").strip()
        if q:
            qs = qs.filter(Q(username__icontains=q) | Q(email__icontains=q))

        status = self.get_status()
        if status == "active":
            qs = qs.filter(is_active=True)
        elif status == "inactive":
            qs = qs.filter(is_active=False)
        elif status == "admins":
            qs = qs.filter(is_superuser=True)
        elif status == "today":
            qs = qs.filter(last_active_date=timezone.localdate())

        return qs.order_by(*self.SORTS[self.get_sort()][1])

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        ranks = rank_map()
        for u in context["users"]:
            u.rank = ranks.get(u.pk)

        everyone = CustomUser.objects.all()
        totals = everyone.aggregate(points=Sum("scores"), completed=Sum("total_completed_tasks"))
        total_users = everyone.count()
        active_users = everyone.filter(is_active=True).count()
        top = everyone.filter(is_active=True).order_by(*LEADERBOARD_ORDER).first()
        context.update({
            "total_users": total_users,
            "active_users": active_users,
            "superuser_count": everyone.filter(is_superuser=True).count(),
            "total_points": totals["points"] or 0,
            "total_completed": totals["completed"] or 0,
            "avg_points": round((totals["points"] or 0) / active_users, 1) if active_users else 0,
            "active_today": everyone.filter(last_active_date=timezone.localdate()).count(),
            "new_this_week": everyone.filter(date_joined__gte=timezone.now() - timedelta(days=7)).count(),
            "top_user": top,
            "today": timezone.localdate(),
            "q": self.request.GET.get("q", "").strip(),
            "sort": self.get_sort(),
            "status": self.get_status(),
            "sort_options": [(k, v[0]) for k, v in self.SORTS.items()],
            "status_options": list(self.STATUSES.items()),
        })
        # Keep search/filter/sort when moving between pages.
        params = self.request.GET.copy()
        params.pop("page", None)
        context["query_string"] = params.urlencode()
        return context


class AdminUserDetailView(SuperuserRequiredMixin, DetailView):
    model = CustomUser
    template_name = "Manager/admin_user_detail.html"
    context_object_name = "member"  # "user" is already the logged-in admin in templates

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        member = self.object
        now = timezone.now()
        tasks = Task.objects.filter(user=member)
        context.update({
            "rank": rank_map().get(member.pk),
            "ranked_users": CustomUser.objects.filter(is_active=True).count(),
            "task_count": tasks.count(),
            "done_count": tasks.filter(finished=True).count(),
            "pending_count": tasks.filter(finished=False).count(),
            "overdue_count": tasks.filter(finished=False, due_date__lt=now).count(),
            "recent_tasks": tasks.select_related("recurring_series").order_by("-created_at")[:10],
            "goals": Goal.objects.filter(user=member).order_by("-created_at")[:10],
            "goal_count": Goal.objects.filter(user=member).count(),
            "recurring": RecurringTasks.objects.filter(user=member),
            "now": now,
            # Control panel
            "role_choices": CustomUser.ROLE_CHOICES,
            "is_self": member.pk == self.request.user.pk,
            "member_log": AdminAction.objects.filter(target=member).select_related("admin")[:10],
        })
        return context
