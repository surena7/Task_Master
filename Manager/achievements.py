"""Achievements: what they are, how hard they are, and when they unlock.

Each achievement has a tier (how tough it is) and a Font Awesome icon. Progress is
measured from the user's stats; `check_achievements(user)` unlocks any that are
newly reached and returns them, so the unlock animation can be shown.
"""
from dataclasses import dataclass

from django.db.models import F
from django.utils import timezone

# Tiers, easiest to toughest.
TIERS = {
    "bronze":   {"rank": 1, "name": "Bronze"},
    "silver":   {"rank": 2, "name": "Silver"},
    "gold":     {"rank": 3, "name": "Gold"},
    "platinum": {"rank": 4, "name": "Platinum"},
    "diamond":  {"rank": 5, "name": "Diamond"},
}


@dataclass(frozen=True)
class Achievement:
    code: str
    name: str
    description: str
    tier: str
    icon: str          # Font Awesome icon name (without "fa-")
    metric: str        # key in user_metrics()
    target: int
    lower_is_better: bool = False  # e.g. leaderboard rank: #1 beats #10

    @property
    def tier_name(self):
        return TIERS[self.tier]["name"]

    @property
    def tier_rank(self):
        return TIERS[self.tier]["rank"]

    def reached(self, value):
        if value is None:
            return False
        return value <= self.target if self.lower_is_better else value >= self.target

    def progress(self, value):
        """0.0 – 1.0 towards the goal."""
        if self.reached(value):
            return 1.0
        if value is None:
            return 0.0
        if self.lower_is_better:
            # e.g. rank 40 -> 10: the closer, the more progress (rough but friendly)
            return max(0.0, min(0.95, self.target / value))
        return max(0.0, min(0.99, value / self.target))

    def progress_text(self, value):
        if self.lower_is_better:
            return f"Now #{value}, need #{self.target}" if value else f"Need #{self.target}"
        return f"{min(value or 0, self.target)} / {self.target}"


A = Achievement
ACHIEVEMENTS = [
    # ——— Completing tasks ———
    A("first_task", "First Step", "Complete your first task.", "bronze", "shoe-prints", "tasks_completed", 1),
    A("tasks_10", "Getting Things Done", "Complete 10 tasks.", "bronze", "check-double", "tasks_completed", 10),
    A("tasks_50", "Task Tamer", "Complete 50 tasks.", "silver", "tasks", "tasks_completed", 50),
    A("tasks_200", "Productivity Machine", "Complete 200 tasks.", "gold", "cogs", "tasks_completed", 200),
    A("tasks_500", "Unstoppable", "Complete 500 tasks.", "platinum", "rocket", "tasks_completed", 500),
    A("tasks_1000", "True Task Master", "Complete 1,000 tasks.", "diamond", "crown", "tasks_completed", 1000),
    # ——— Points ———
    A("points_100", "Century", "Earn 100 points.", "bronze", "coins", "points", 100),
    A("points_500", "High Scorer", "Earn 500 points.", "silver", "star", "points", 500),
    A("points_1000", "Point Hoarder", "Earn 1,000 points.", "gold", "gem", "points", 1000),
    A("points_5000", "Point Legend", "Earn 5,000 points.", "diamond", "trophy", "points", 5000),
    # ——— Daily streak ———
    A("streak_3", "Warming Up", "Reach a 3-day streak.", "bronze", "fire", "best_streak", 3),
    A("streak_7", "On Fire", "Reach a 7-day streak.", "silver", "fire-alt", "best_streak", 7),
    A("streak_30", "Blazing Month", "Reach a 30-day streak.", "gold", "burn", "best_streak", 30),
    A("streak_100", "Eternal Flame", "Reach a 100-day streak.", "diamond", "sun", "best_streak", 100),
    # ——— Big days & timing ———
    A("busy_day", "Busy Bee", "Complete 10 tasks in a single day.", "silver", "bolt", "best_day", 10),
    A("early_bird", "Early Bird", "Complete a task before 7 AM.", "bronze", "feather-alt", "early_tasks", 1),
    A("night_owl", "Night Owl", "Complete a task after 11 PM.", "bronze", "moon", "late_tasks", 1),
    A("punctual_25", "Always On Time", "Complete 25 tasks before they are due.", "gold", "stopwatch", "on_time", 25),
    # ——— Goals ———
    A("first_goal", "Dreamer", "Set your first goal.", "bronze", "bullseye", "goals", 1),
    A("goal_done", "Goal Getter", "Complete a goal.", "silver", "flag-checkered", "goals_completed", 1),
    A("goals_done_5", "Visionary", "Complete 5 goals.", "platinum", "mountain", "goals_completed", 5),
    # ——— Habits & organising ———
    A("first_recurring", "Creature of Habit", "Make a task repeat on a schedule.", "bronze", "sync-alt", "recurring", 1),
    A("tags_5", "Organizer", "Create 5 tags.", "bronze", "tags", "tags", 5),
    A("notifications_on", "Always in the Loop", "Turn on reminder notifications on a device.", "bronze", "bell", "devices", 1),
    # ——— Leaderboard ———
    A("top_10", "Rising Star", "Reach the leaderboard's top 10.", "gold", "chart-line", "rank", 10, lower_is_better=True),
    A("rank_1", "Champion", "Reach #1 on the leaderboard.", "platinum", "medal", "rank", 1, lower_is_better=True),
]
BY_CODE = {a.code: a for a in ACHIEVEMENTS}


def user_metrics(user):
    """Everything the achievements are measured against."""
    from .models import Goal, PushSubscription, RecurringTasks, Tag, Task
    from .profile_views import leaderboard_place

    finished = Task.objects.filter(user=user, finished=True, completed_at__isnull=False)
    today = timezone.localdate()
    place, _ = leaderboard_place(user)
    goals = Goal.objects.filter(user=user)
    return {
        "tasks_completed": user.total_completed_tasks,
        "points": user.scores,
        "best_streak": max(user.longest_streak, user.streak),
        "best_day": user.TCTC if user.last_active_date == today else 0,
        # Hour lookups use the site's time zone.
        "early_tasks": finished.filter(completed_at__hour__lt=7).count(),
        "late_tasks": finished.filter(completed_at__hour__gte=23).count(),
        "on_time": finished.filter(completed_at__lte=F("due_date")).count(),
        "goals": goals.count(),
        "goals_completed": goals.filter(status="completed").count(),
        "recurring": RecurringTasks.objects.filter(user=user).count(),
        "tags": Tag.objects.filter(user=user).count(),
        "devices": PushSubscription.objects.filter(user=user).count(),
        "rank": place,
    }


def check_achievements(user):
    """Unlock every achievement the user has newly reached. Returns the new UserAchievement rows."""
    from .models import UserAchievement

    if not user.is_authenticated or not user.is_active:
        return []
    have = set(UserAchievement.objects.filter(user=user).values_list("code", flat=True))
    missing = [a for a in ACHIEVEMENTS if a.code not in have]
    if not missing:
        return []
    metrics = user_metrics(user)
    new = []
    for ach in missing:
        if ach.reached(metrics.get(ach.metric)):
            obj, created = UserAchievement.objects.get_or_create(user=user, code=ach.code)
            if created:
                new.append(obj)
    return new


def achievement_overview(user):
    """All achievements with unlocked/progress info, best first for the profile grid."""
    from .models import UserAchievement

    unlocked = {ua.code: ua for ua in UserAchievement.objects.filter(user=user)}
    metrics = user_metrics(user)
    items = []
    for ach in ACHIEVEMENTS:
        value = metrics.get(ach.metric)
        ua = unlocked.get(ach.code)
        items.append({
            "a": ach,
            "unlocked": ua is not None,
            "unlocked_at": ua.unlocked_at if ua else None,
            "progress": 100 if ua else round(ach.progress(value) * 100),
            "progress_text": ach.progress_text(value),
        })
    # Unlocked first (toughest, then newest), then locked ones closest to done.
    items.sort(key=lambda i: (
        0 if i["unlocked"] else 1,
        -i["a"].tier_rank if i["unlocked"] else -i["progress"],
        -(i["unlocked_at"].timestamp() if i["unlocked_at"] else 0),
        i["a"].tier_rank,
    ))
    counts = {code: {"name": t["name"], "have": 0, "total": 0} for code, t in TIERS.items()}
    for i in items:
        counts[i["a"].tier]["total"] += 1
        counts[i["a"].tier]["have"] += int(i["unlocked"])
    total = len(items)
    have = sum(1 for i in items if i["unlocked"])
    return {
        "items": items,
        "unlocked_count": have,
        "total": total,
        "percent": round(have * 100 / total) if total else 0,
        "tiers": counts,
    }
