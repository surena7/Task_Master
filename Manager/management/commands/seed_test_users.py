"""Add (or remove) fake users for trying out the leaderboard.

    python manage.py seed_test_users            # add 20 test users
    python manage.py seed_test_users --count 5  # add a different number
    python manage.py seed_test_users --delete   # remove all of them again

Test users have emails ending in @example.test so they are easy to spot and
remove. They all share the password below (for logging in as one of them).
"""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from Manager.models import CustomUser

TEST_DOMAIN = "example.test"
TEST_PASSWORD = "TestUser!2026"

NAMES = [
    "sara", "ali", "maryam", "reza", "nika", "omid", "leila", "amir", "zahra", "hamed",
    "parisa", "kian", "mina", "arash", "yasmin", "dariush", "shirin", "babak", "neda", "farid",
    "roya", "kaveh", "elham", "pouya", "taraneh", "sina", "golnaz", "nima", "azadeh", "behzad",
]


class Command(BaseCommand):
    help = "Add fake users with different scores to try out the leaderboard (or remove them with --delete)."

    def add_arguments(self, parser):
        parser.add_argument("--count", type=int, default=20, help="How many test users to add (default 20, max 30).")
        parser.add_argument("--delete", action="store_true", help="Delete all test users instead.")

    def handle(self, *args, count, delete, **options):
        test_users = CustomUser.objects.filter(email__endswith=f"@{TEST_DOMAIN}")

        if delete:
            n = test_users.count()
            test_users.delete()
            self.stdout.write(self.style.SUCCESS(f"Deleted {n} test user(s)."))
            return

        count = max(1, min(count, len(NAMES)))
        now = timezone.now()
        created = 0
        for i, name in enumerate(NAMES[:count]):
            email = f"{name}@{TEST_DOMAIN}"
            if CustomUser.objects.filter(email=email).exists():
                continue
            # Scores from ~320 down; every 5th user ties with the one before to show tie-breaking.
            scores = 320 - i * 16 + (16 if i % 5 == 4 else 0)
            user = CustomUser.objects.create_user(
                email=email,
                password=TEST_PASSWORD,
                scores=scores,
                total_completed_tasks=scores // 6,
            )
            # Spread join dates so ties are broken by who joined first.
            CustomUser.objects.filter(pk=user.pk).update(date_joined=now - timedelta(days=60 - i))
            created += 1
            self.stdout.write(f"  {user.username:<10} {scores:>4} pts")

        self.stdout.write(self.style.SUCCESS(
            f"Added {created} test user(s). Remove them with: python manage.py seed_test_users --delete"
        ))
