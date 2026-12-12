"""Add (or remove) fake users for trying out the leaderboard.

    python manage.py seed_test_users            # add 20 test users
    python manage.py seed_test_users --count 5  # add a different number
    python manage.py seed_test_users --delete   # remove all of them again
    python manage.py seed_test_users --rename   # give older demo players their English names
    python manage.py seed_test_users --refresh  # keep the demo players' streaks going up to today

Test users have emails ending in @example.test so they are easy to spot and
remove. They all share the password below (for logging in as one of them).
They get daily streaks (every flame stage), the achievements they've earned
and have the new-user tour marked as done, so the demo looks lively.
"""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from Manager.achievements import check_achievements
from Manager.models import CustomUser, UserAchievement

TEST_DOMAIN = "example.test"
TEST_PASSWORD = "TestUser!2026"

# Daily streaks for the demo players, covering every flame stage (ember to legendary).
STREAKS = [120, 45, 18, 9, 4, 2, 1, 0, 33, 14, 7, 3, 1, 0, 5, 2, 0, 11, 1, 0, 6]

# Demo players: (first name, last name). Usernames and emails are made from them,
# e.g. emily.carter / emily.carter@example.test.
NAMES = [
    ("Emily", "Carter"), ("James", "Wilson"), ("Olivia", "Bennett"), ("Michael", "Turner"),
    ("Sophia", "Reed"), ("Daniel", "Brooks"), ("Grace", "Mitchell"), ("Ethan", "Parker"),
    ("Chloe", "Adams"), ("Ryan", "Cooper"), ("Hannah", "Foster"), ("Lucas", "Gray"),
    ("Lily", "Hughes"), ("Nathan", "Price"), ("Ava", "Morgan"), ("Samuel", "Ward"),
    ("Ella", "Ross"), ("Owen", "Hayes"), ("Mia", "Collins"), ("Henry", "Shaw"),
    ("Zoe", "Palmer"), ("Leo", "Harris"), ("Ruby", "Clarke"), ("Adam", "Fisher"),
    ("Isla", "Graham"), ("Noah", "Bailey"), ("Amelia", "Stone"), ("Oliver", "Grant"),
    ("Lucy", "Barnes"), ("Thomas", "Webb"),
]

# Emails of demo players made by older versions of this command (same order as NAMES).
OLD_NAMES = [
    "sara", "ali", "maryam", "reza", "nika", "omid", "leila", "amir", "zahra", "hamed",
    "parisa", "kian", "mina", "arash", "yasmin", "dariush", "shirin", "babak", "neda", "farid",
    "roya", "kaveh", "elham", "pouya", "taraneh", "sina", "golnaz", "nima", "azadeh", "behzad",
]


def handle_for(first, last):
    return f"{first}.{last}".lower()


class Command(BaseCommand):
    help = "Add fake users with different scores to try out the leaderboard (or remove them with --delete)."

    def add_arguments(self, parser):
        parser.add_argument("--count", type=int, default=20, help="How many test users to add (default 20, max 30).")
        parser.add_argument("--delete", action="store_true", help="Delete all test users instead.")
        parser.add_argument("--rename", action="store_true",
                            help="Give demo players from older versions their English names (keeps their points).")
        parser.add_argument("--refresh", action="store_true",
                            help="Bring the demo players' streaks up to today, as if they kept completing a task every day.")

    def handle(self, *args, count, delete, rename, refresh, **options):
        test_users = CustomUser.objects.filter(email__endswith=f"@{TEST_DOMAIN}")

        if refresh:
            self.refresh_streaks()
            return

        if rename:
            done = 0
            for old, (first, last) in zip(OLD_NAMES, NAMES):
                handle = handle_for(first, last)
                user = CustomUser.objects.filter(email=f"{old}@{TEST_DOMAIN}").first()
                if not user or CustomUser.objects.filter(username__iexact=handle).exclude(pk=user.pk).exists():
                    continue
                CustomUser.objects.filter(pk=user.pk).update(
                    username=handle, email=f"{handle}@{TEST_DOMAIN}", first_name=first, last_name=last)
                self.stdout.write(f"  {user.username:<18} -> {first} {last} ({handle})")
                done += 1
            self.stdout.write(self.style.SUCCESS(f"Renamed {done} demo player(s)."))
            return

        if delete:
            n = test_users.count()
            test_users.delete()
            self.stdout.write(self.style.SUCCESS(f"Deleted {n} test user(s)."))
            return

        count = max(1, min(count, len(NAMES)))
        now = timezone.now()
        today = timezone.localdate()
        created = []
        for i, (first, last) in enumerate(NAMES[:count]):
            handle = handle_for(first, last)
            email = f"{handle}@{TEST_DOMAIN}"
            if CustomUser.objects.filter(email=email).exists():
                continue
            # Scores from ~320 down; every 5th user ties with the one before to show tie-breaking.
            scores = 320 - i * 16 + (16 if i % 5 == 4 else 0)
            streak = STREAKS[i % len(STREAKS)]
            # Every 4th player hasn't completed anything today yet, so their flame is "at risk".
            streak_day = None if not streak else (today - timedelta(days=1) if i % 4 == 3 else today)
            user = CustomUser.objects.create_user(
                email=email,
                password=TEST_PASSWORD,
                first_name=first,
                last_name=last,
                scores=scores,
                total_completed_tasks=scores // 6,
                current_streak=streak,
                longest_streak=max(streak, streak + (i % 3) * 4),
                last_streak_date=streak_day,
                last_active_date=today if i % 3 != 2 else today - timedelta(days=2),
                TCTC=(i % 4) if i % 3 != 2 else 0,
                tutorial_completed_at=now,  # demo players don't need the new-user tour
            )
            # Spread join dates so ties are broken by who joined first.
            CustomUser.objects.filter(pk=user.pk).update(date_joined=now - timedelta(days=60 - i), username=handle)
            created.append(user)

        # Unlock the achievements they have earned, so their profiles show badges
        # (marked as seen: the unlock animation is only for real users).
        for user in created:
            user.refresh_from_db()
            unlocked = check_achievements(user)
            UserAchievement.objects.filter(user=user).update(seen=True)
            self.stdout.write(f"  {user.username:<18} {user.scores:>4} pts · {user.streak:>3}-day streak · {len(unlocked)} badges")

        self.stdout.write(self.style.SUCCESS(
            f"Added {len(created)} test user(s). Remove them with: python manage.py seed_test_users --delete"
        ))

    def refresh_streaks(self):
        """Demo players with a streak "keep going": their streak grows by the days that passed,
        and their last day becomes today (every 4th one yesterday, so their flame is at risk)."""
        today = timezone.localdate()
        emails = {f"{handle_for(f, l)}@{TEST_DOMAIN}": i for i, (f, l) in enumerate(NAMES)}
        emails.update({f"{old}@{TEST_DOMAIN}": i for i, old in enumerate(OLD_NAMES)})
        updated = 0
        for user in CustomUser.objects.filter(email__in=emails, current_streak__gt=0, last_streak_date__isnull=False):
            target = today - timedelta(days=1) if emails[user.email] % 4 == 3 else today
            gap = (target - user.last_streak_date).days
            if gap <= 0:
                continue
            streak = user.current_streak + gap
            CustomUser.objects.filter(pk=user.pk).update(
                current_streak=streak, longest_streak=max(user.longest_streak, streak), last_streak_date=target)
            updated += 1
        self.stdout.write(self.style.SUCCESS(f"Brought {updated} demo player streak(s) up to date."))
