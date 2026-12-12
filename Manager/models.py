from django.db import models
from django.conf import settings
from django.utils import timezone
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator , MinValueValidator
from django.db import transaction
from datetime import timedelta
import calendar
from dateutil.relativedelta import relativedelta






class Tag(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tags", null=True, blank=True)
    name = models.CharField(max_length=30)
    color = models.CharField(max_length=30, default="#ffffff")

    class Meta:
        unique_together = [["name", "user"]] 

    def __str__(self):
        return self.name


class Task(models.Model):
    PRIORITY = (
        ("1", "📋 No priority"),
        ("2", "⏰ Urgent, not important"),
        ("3", "🗂️ Neither urgent nor important"),
        ("4", "📌 Important, not urgent"),
        ("5", "⚡ Urgent & Important"),
    )
    # Most important first: used for "Sort by priority" (the codes above aren't in that order).
    PRIORITY_RANK = {"5": 1, "4": 2, "2": 3, "3": 4, "1": 5}

    REMINDER_OPTIONS = (
        ("none", "No Reminder"),
        ("before", "Send Reminder Before Due Date"),
        ("custom", "Custom Reminder Date"),
        ("on_time", "On Due Date"), 
    )

    title = models.CharField(max_length=100)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    priority = models.CharField(max_length=30, choices=PRIORITY, default="3")
    description = models.TextField(blank=True)
    tags = models.ManyToManyField(Tag, blank=True, related_name="tasks")
    finished = models.BooleanField(default=False)
    # True once completing this task has earned points (so restore + complete can't farm points).
    points_counted = models.BooleanField(default=False)
    due_date = models.DateTimeField(db_index=True, verbose_name="Due Date")
    start_date = models.DateTimeField(null=True, blank=True)
    reminder_enabled = models.BooleanField(default=False)
    reminder_type = models.CharField(max_length=30, choices=REMINDER_OPTIONS, default="none")
    reminder_date = models.DateTimeField(null=True, blank=True)
    # For reminder_type "before": how many minutes before the due date.
    reminder_offset_minutes = models.PositiveIntegerField(default=60)
    # When the reminder should go out (worked out in save(); None = no reminder).
    reminder_at = models.DateTimeField(null=True, blank=True, db_index=True)
    reminder_sent = models.BooleanField(default=False)
    # When delivery failed for a moment (no network, push service busy): when to try again.
    reminder_next_try = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    estimated_minutes = models.PositiveIntegerField(null=True, blank=True)
    spent_minutes = models.PositiveIntegerField(default=0)
    # Set while the task's stopwatch is running; the time is added to spent_minutes when it stops.
    timer_started_at = models.DateTimeField(null=True, blank=True)
    parent_task = models.ForeignKey("self" , on_delete=models.SET_NULL , null=True , blank=True , related_name="child_task")
    # The repeat schedule this task was created from (None for normal tasks).
    recurring_series = models.ForeignKey("RecurringTasks", on_delete=models.SET_NULL, null=True, blank=True, related_name="instances")

    # Choices for the single "Reminder" menu in the task form: value -> label.
    # Numbers are "minutes before the due time".
    REMINDER_PRESETS = [
        ("none", "No reminder"),
        ("on_time", "At the due time"),
        ("5", "5 minutes before"),
        ("10", "10 minutes before"),
        ("15", "15 minutes before"),
        ("30", "30 minutes before"),
        ("60", "1 hour before"),
        ("120", "2 hours before"),
        ("1440", "1 day before"),
        ("2880", "2 days before"),
        ("10080", "1 week before"),
        ("custom", "At a specific date & time…"),
    ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._saved_reminder_at = instance.__dict__.get("reminder_at")
        return instance

    def compute_reminder_at(self):
        if not self.reminder_enabled or self.reminder_type == "none":
            return None
        if self.reminder_type == "custom":
            return self.reminder_date
        if not self.due_date:
            return None
        if self.reminder_type == "on_time":
            return self.due_date
        if self.reminder_type == "before":
            return self.due_date - timedelta(minutes=self.reminder_offset_minutes or 0)
        return None

    def save(self, *args, **kwargs):
        if self.finished and not self.completed_at:
            self.completed_at = timezone.now()
        update_fields = kwargs.get("update_fields")
        if update_fields is None or {"due_date", "reminder_enabled", "reminder_type", "reminder_date",
                                     "reminder_offset_minutes", "reminder_at"} & set(update_fields):
            new_at = self.compute_reminder_at()
            if new_at != getattr(self, "_saved_reminder_at", None):
                self.reminder_sent = False  # a new reminder time goes out again
                self.reminder_next_try = None
            self.reminder_at = new_at
            if update_fields is not None:
                kwargs["update_fields"] = set(update_fields) | {"reminder_at", "reminder_sent", "reminder_next_try"}
        super().save(*args, **kwargs)
        self._saved_reminder_at = self.reminder_at

    def needs_reminder(self, now=None):
        if not self.reminder_at or self.reminder_sent or self.finished:
            return False
        return (now or timezone.now()) >= self.reminder_at

    @property
    def reminder_description(self):
        """Human text like '30 minutes before' or 'At May 3, 14:00'."""
        if not self.reminder_at:
            return "No reminder"
        if self.reminder_type == "custom":
            return f"At {timezone.localtime(self.reminder_at):%b %d, %Y %H:%M}"
        if self.reminder_type == "on_time":
            return "At the due time"
        labels = dict(self.REMINDER_PRESETS)
        return labels.get(str(self.reminder_offset_minutes), f"{self.reminder_offset_minutes} minutes before")

    def reminder_mark_sent(self):
        self.reminder_sent = True
        self.save(update_fields=["reminder_sent"])

    def __str__(self):
        return self.title

    def subtree_ids(self):
        """This task's id plus the ids of all its subtasks (at any depth)."""
        ids, level = {self.pk}, {self.pk}
        while level:
            level = set(Task.objects.filter(parent_task_id__in=level).exclude(pk__in=ids).values_list("pk", flat=True))
            ids |= level
        return ids

    @staticmethod
    def format_minutes(minutes):
        """75 -> '1 h 15 min', 45 -> '45 min', 120 -> '2 h'."""
        minutes = int(minutes or 0)
        hours, rest = divmod(minutes, 60)
        if hours and rest:
            return f"{hours} h {rest} min"
        return f"{hours} h" if hours else f"{rest} min"

    @property
    def estimated_display(self):
        return self.format_minutes(self.estimated_minutes) if self.estimated_minutes else ""

    @property
    def spent_display(self):
        return self.format_minutes(self.spent_minutes)

    @property
    def time_progress(self):
        """Time spent as a percentage of the estimate (capped at 100 for the bar)."""
        if not self.estimated_minutes:
            return 0
        return min(100, round(self.spent_minutes * 100 / self.estimated_minutes))

    @property
    def over_estimate(self):
        return bool(self.estimated_minutes) and self.spent_minutes > self.estimated_minutes

    # ——— Stopwatch ———
    # A forgotten stopwatch never adds more than this in one go.
    TIMER_MAX_MINUTES = 12 * 60

    @property
    def timer_running(self):
        return self.timer_started_at is not None

    def start_timer(self, now=None):
        if not self.timer_running:
            self.timer_started_at = now or timezone.now()
            self.save(update_fields=["timer_started_at", "updated_at"])

    def stop_timer(self, now=None):
        """Stop the stopwatch and add the time to spent_minutes. Returns (minutes added, capped?)."""
        if not self.timer_running:
            return 0, False
        seconds = max(0, ((now or timezone.now()) - self.timer_started_at).total_seconds())
        minutes = round(seconds / 60)
        if seconds >= 30:
            minutes = max(1, minutes)   # anything from 30 seconds counts as a minute
        capped = minutes > self.TIMER_MAX_MINUTES
        minutes = min(minutes, self.TIMER_MAX_MINUTES)
        self.spent_minutes += minutes
        self.timer_started_at = None
        self.save(update_fields=["spent_minutes", "timer_started_at", "updated_at"])
        return minutes, capped




class RecurringTasks(models.Model):
    """A repeat schedule ("series") for a task.

    The series stores a copy of the task's details and the schedule. Task
    instances are created from it when their scheduled day arrives (see
    ``spawn_due``). Instances point back to the series through
    ``Task.recurring_series``, so finishing or deleting an instance never
    affects the schedule; only deleting the series stops it.
    """

    Options = [
        ("daily", "Daily"),
        ("weekly", "Weekly"),
        ("monthly", "Monthly"),
        ("annually", "Annually"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name="recurring_tasks",
    )

    # ——— Copy of the task's details, used for every new occurrence ———
    title = models.CharField(max_length=100, null=True)
    description = models.TextField(blank=True, default="")
    priority = models.CharField(max_length=30, choices=Task.PRIORITY, default="3")
    estimated_minutes = models.PositiveIntegerField(null=True, blank=True)
    reminder_enabled = models.BooleanField(default=False)
    reminder_type = models.CharField(max_length=30, choices=Task.REMINDER_OPTIONS, default="none")
    reminder_offset_minutes = models.PositiveIntegerField(default=60)
    tags = models.ManyToManyField(Tag, blank=True, related_name="recurring_tasks")

    # ——— Scheduling ———
    repeat_cycle = models.CharField(max_length=21, choices=Options, default="daily")
    # "Repeat every N days / weeks / months / years"
    custom_repeat_cycle = models.PositiveSmallIntegerField(
        default=1, validators=[MinValueValidator(1), MaxValueValidator(365)],
    )
    week_days = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(7)], blank=True, null=True,
    )
    month_days = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(31)], blank=True, null=True,
    )
    end_of_the_cycle = models.DateField(blank=True, null=True)
    is_active = models.BooleanField(default=True)
    # Due date of the most recent occurrence; the schedule continues from here.
    last_occurrence = models.DateTimeField(null=True, blank=True)
    # Due date of the next occurrence; None means the series has ended.
    next_occurrence = models.DateTimeField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    update_date = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["next_occurrence"]

    def __str__(self):
        return self.title or "(no title)"

    # ---------- schedule ----------

    @staticmethod
    def _with_day(dt, day):
        """Move ``dt`` to ``day`` of its month, clamped to the month's last day."""
        last_day = calendar.monthrange(dt.year, dt.month)[1]
        return dt.replace(day=min(day, last_day))

    def get_next_occurrence(self, from_date=None):
        """Return the occurrence that follows ``from_date``, or None if the cycle has ended."""
        base = from_date or self.last_occurrence or self.next_occurrence
        if base is None:
            return None
        base = timezone.localtime(base)
        n = self.custom_repeat_cycle or 1
        nxt = None

        if self.repeat_cycle == "daily":
            nxt = base + timedelta(days=n)

        elif self.repeat_cycle == "weekly":
            if self.week_days:
                delta = (self.week_days - base.isoweekday()) % 7
                nxt = base + timedelta(days=delta or 7 * n)
            else:
                nxt = base + timedelta(weeks=n)

        elif self.repeat_cycle == "monthly":
            day = self.month_days or base.day
            same_month = self._with_day(base, day)
            if same_month > base:
                nxt = same_month
            else:
                nxt = self._with_day(base.replace(day=1) + relativedelta(months=n), day)

        elif self.repeat_cycle == "annually":
            nxt = base + relativedelta(years=n)

        if nxt is None:
            return None
        if self.end_of_the_cycle and nxt.date() > self.end_of_the_cycle:
            return None
        return nxt

    @staticmethod
    def appear_at(occurrence):
        """An occurrence shows up on the dashboard at the start of its due day."""
        return timezone.localtime(occurrence).replace(hour=0, minute=0, second=0, microsecond=0)

    # ---------- copying details ----------

    def copy_details_from(self, task):
        """Copy a task's details into the series (call save() afterwards, then copy_tags_from)."""
        self.title = task.title
        self.description = task.description or ""
        self.priority = task.priority
        self.estimated_minutes = task.estimated_minutes
        self.reminder_enabled = task.reminder_enabled
        self.reminder_type = task.reminder_type
        self.reminder_offset_minutes = task.reminder_offset_minutes
        if task.reminder_type == "custom" and task.reminder_date and task.due_date:
            # A fixed date can't repeat; keep the same lead time before the due date instead.
            lead = task.due_date - task.reminder_date
            self.reminder_type = "before"
            self.reminder_offset_minutes = max(0, int(lead.total_seconds() // 60))

    def copy_tags_from(self, task):
        self.tags.set(task.tags.all())

    def latest_instance(self):
        return self.instances.order_by("-due_date", "-pk").first()

    # ---------- creating occurrences ----------

    def create_instance(self, due):
        reminder_type = self.reminder_type
        if reminder_type == "custom":
            # Older schedules may still say "custom"; a fixed date can't repeat.
            reminder_type = "before"
        task = Task.objects.create(
            user=self.user,
            title=self.title or "Recurring task",
            description=self.description,
            priority=self.priority,
            due_date=due,
            estimated_minutes=self.estimated_minutes,
            reminder_enabled=self.reminder_enabled,
            reminder_type=reminder_type,
            reminder_offset_minutes=self.reminder_offset_minutes,
            recurring_series=self,
        )
        task.tags.set(self.tags.all())
        RecurringTasks.objects.filter(pk=self.pk).update(last_occurrence=due)
        self.last_occurrence = due
        return task

    def spawn_if_due(self, now=None):
        """Create the next task if its day has come. Returns the new task or None."""
        now = now or timezone.now()
        occ = self.next_occurrence
        if not self.is_active or occ is None or self.appear_at(occ) > now:
            return None

        # If several occurrences were missed (e.g. the user was away), only
        # create the most recent one instead of a pile of old tasks.
        following = self.get_next_occurrence(occ)
        for _ in range(10000):
            if following is None or self.appear_at(following) > now:
                break
            occ, following = following, self.get_next_occurrence(following)

        with transaction.atomic():
            # Claim this occurrence so two requests at once can't both create it.
            claimed = RecurringTasks.objects.filter(
                pk=self.pk, next_occurrence=self.next_occurrence,
            ).update(next_occurrence=following)
            if not claimed:
                return None
            self.next_occurrence = following
            return self.create_instance(occ)

    @classmethod
    def spawn_due(cls, user=None, now=None):
        """Create every task whose scheduled day has arrived. Returns the new tasks."""
        now = now or timezone.now()
        # Rough pre-filter with one spare day, because "tomorrow" starts at a different moment
        # in every time zone; each series then decides on its owner's own calendar.
        start_of_tomorrow = cls.appear_at(now) + timedelta(days=2)
        qs = cls.objects.filter(
            is_active=True,
            next_occurrence__isnull=False,
            next_occurrence__lt=start_of_tomorrow,
        ).select_related("user")
        if user is not None:
            qs = qs.filter(user=user)
        created = []
        for rec in qs:
            with timezone.override(rec.user.tzinfo if rec.user.timezone else timezone.get_current_timezone()):
                task = rec.spawn_if_due(now)
            if task:
                created.append(task)
        return created


class Goal(models.Model) :
    
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
        ('canceled', 'Canceled'),
        ('postponed', 'Postponed'),
    ]

    PRIORITY_CHOICES = [
        (1, 'Low'),
        (2, 'Medium'),
        (3, 'High'),
        (4, 'Urgent'),
    ]

    
    user = models.ForeignKey(settings.AUTH_USER_MODEL , on_delete=models.CASCADE , related_name="goals")
    title = models.CharField(max_length=301)
    status = models.CharField(max_length=20,choices=STATUS_CHOICES,default='pending',verbose_name="Status")
    progress_percentage = models.PositiveSmallIntegerField(default=0,validators=[MaxValueValidator(100)],verbose_name="Progress Percentage")
    priority = models.PositiveSmallIntegerField(choices=PRIORITY_CHOICES,default=2,verbose_name="Priority")
    description = models.TextField(null=True , blank=True)
    tag = models.ManyToManyField(Tag , blank=True)
    start_date = models.DateField(null=True , blank=True, verbose_name="Start Date")
    due_date = models.DateField(blank=True , null=True)
    created_at = models.DateField(auto_now_add=True)
    updated_at = models.DateField(auto_now=True)
    
    class Meta :
        ordering = ["-created_at"]

    def __str__(self) :
        return self.title
    
    
        
        
        
        
# Register Section



class CustomUserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError('Email is required!')
        email = self.normalize_email(email)
        validate_email(email)
        username = email.split('@')[0]
        base_username = username
        counter = 1
        while self.model.objects.filter(username=username).exists():
            username = f"{base_username}{counter}"
            counter += 1
        user = self.model(email=email, username=username, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)
        return self.create_user(email, password, **extra_fields)


class CustomUser(AbstractUser):
    username = models.CharField(
        max_length=150,
        unique=True,
        blank=True,
        null=True,
        help_text="Optional. You can change this later in your profile."
    )
    email = models.EmailField(
        unique=True,
        validators=[validate_email],
        error_messages={'unique': "This email is already registered!"}
    )
    can_change_username = models.BooleanField(default=True)
    username_changed_at = models.DateTimeField(null=True, blank=True)
    scores = models.PositiveIntegerField(default=0 , verbose_name="Scores")
    last_active_date = models.DateField(null=True , blank=True , verbose_name="Last Active Date")
    #Today's completed tasks count
    TCTC = models.PositiveIntegerField(default=0 , verbose_name="Today's completed tasks count")
    task_reward = models.BooleanField(default=False)
    total_completed_tasks = models.PositiveIntegerField(default=0 , verbose_name="Total completed tasks")
    # Set by the admin control panel when the account is banned (is_active=False).
    banned_at = models.DateTimeField(null=True, blank=True)
    ban_reason = models.CharField(max_length=300, blank=True, default="")
    # Daily streak: consecutive days with at least one completed task.
    current_streak = models.PositiveIntegerField(default=0)
    longest_streak = models.PositiveIntegerField(default=0)
    last_streak_date = models.DateField(null=True, blank=True)  # last day a task was completed
    # Guided tour for new users: None = not finished or skipped yet (starts automatically).
    tutorial_completed_at = models.DateTimeField(null=True, blank=True)
    tutorial_skipped = models.BooleanField(default=False)
    # The user's own time zone (e.g. "Asia/Tehran"), reported by their browser. Dates and times
    # they type are read in this zone, and reminders sent in the background are worded in it.
    timezone = models.CharField(max_length=64, blank=True, default="")
    # Email the reminder when no phone/computer could receive the notification.
    email_reminders = models.BooleanField(default=True)

    @property
    def tzinfo(self):
        """The user's time zone (falls back to the site's TIME_ZONE)."""
        from Manager.timezones import zone_or_default
        return zone_or_default(self.timezone)

    ROLE_MEMBER, ROLE_STAFF, ROLE_SUPERUSER = "member", "staff", "superuser"
    ROLE_CHOICES = [
        (ROLE_MEMBER, "Member"),
        (ROLE_STAFF, "Staff (can open Django admin)"),
        (ROLE_SUPERUSER, "Superuser (full control)"),
    ]

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []

    objects = CustomUserManager()

    @property
    def role(self):
        if self.is_superuser:
            return self.ROLE_SUPERUSER
        if self.is_staff:
            return self.ROLE_STAFF
        return self.ROLE_MEMBER

    def get_role_display(self):
        return {self.ROLE_SUPERUSER: "Superuser", self.ROLE_STAFF: "Staff", self.ROLE_MEMBER: "Member"}[self.role]

    @property
    def is_banned(self):
        return not self.is_active and self.banned_at is not None

    # ---------- Daily streak ----------

    @property
    def streak(self):
        """The streak as it stands today: it survives until the end of the day after the last completion."""
        if not self.last_streak_date:
            return 0
        days_since = (timezone.localdate() - self.last_streak_date).days
        return self.current_streak if days_since <= 1 else 0

    @property
    def streak_at_risk(self):
        """True when the streak is alive but nothing has been completed today yet."""
        return self.streak > 0 and self.last_streak_date != timezone.localdate()

    def record_streak_day(self, day=None):
        """Count ``day`` (default today) as a day with a completed task.

        Returns True if the streak went up (first completion of the day)."""
        day = day or timezone.localdate()
        if self.last_streak_date == day:
            return False
        if self.last_streak_date == day - timedelta(days=1):
            self.current_streak += 1
        else:
            self.current_streak = 1
        self.last_streak_date = day
        self.longest_streak = max(self.longest_streak, self.current_streak)
        self.save(update_fields=["current_streak", "longest_streak", "last_streak_date"])
        return True

    
    def add_score(self , amount):
        self.scores += amount
        self.save(update_fields = ["scores"])
        
    def subtract_score(self , amount):
        self.scores = max(0 , self.scores-amount)
        self.save(update_fields = ["scores"])
    
    def reset_daily_counters(self) :
        today = timezone.localdate()
        if self.last_active_date != today :
            self.last_active_date = today
            self.TCTC = 0
            self.task_reward = False
            return True
        return False
    
    def daily_login_reward(self) :
        is_new_day = self.reset_daily_counters()
        if is_new_day :
            self.scores += 5
            self.save(update_fields=["scores" , "last_active_date" , "TCTC" , "task_reward"])
            return 5
        return 0
    
    def task_score(self) :
        self.reset_daily_counters()
        earned_score = 0
        reward_score = 0
        if self.TCTC < 10 :
            earned_score += 5
        self.TCTC += 1
        if self.TCTC >= 3 and not self.task_reward :
            reward_score = 10
            self.task_reward = True
        total = earned_score + reward_score
        self.scores += total
        self.total_completed_tasks += 1
        self.save(update_fields=["scores","TCTC","task_reward","last_active_date","total_completed_tasks"])
        return earned_score , reward_score , self.TCTC
    
    def substract_scores(self , amount) :
        self.scores = max(0 , self.scores - amount)
        self.save(update_fields=["scores"])       
                       
    def save(self, *args, **kwargs):
        if not self.username:
            base_username = self.email.split('@')[0]
            username = base_username
            counter = 1
            while CustomUser.objects.filter(username=username).exclude(pk=self.pk).exists():
                username = f"{base_username}{counter}"
                counter += 1
            self.username = username
        super().save(*args, **kwargs)

    USERNAME_MIN, USERNAME_MAX = 3, 30
    USERNAME_PATTERN = r"^[A-Za-z0-9._-]+$"

    def username_problem(self, new_username):
        """Return why ``new_username`` can't be used, or None if it is fine."""
        import re
        if not self.can_change_username:
            return "You have already used your one username change. Ask an admin if you need another."
        if len(new_username) < self.USERNAME_MIN:
            return f"Username must be at least {self.USERNAME_MIN} characters."
        if len(new_username) > self.USERNAME_MAX:
            return f"Username must be at most {self.USERNAME_MAX} characters."
        if not re.match(self.USERNAME_PATTERN, new_username):
            return "Use only letters, numbers, dots (.), underscores (_) and hyphens (-). No spaces."
        if new_username == self.username:
            return "That is already your username."
        if CustomUser.objects.filter(username__iexact=new_username).exclude(pk=self.pk).exists():
            return "This username is already taken."
        return None

    def change_username(self, new_username):
        problem = self.username_problem(new_username)
        if problem:
            raise ValueError(problem)
        self.username = new_username
        self.can_change_username = False
        self.username_changed_at = timezone.now()
        self.save(update_fields=["username", "can_change_username", "username_changed_at"])

    def __str__(self):
        return self.email

class AdminAction(models.Model):
    """A record of something an admin did in the control panel (who, to whom, what, when)."""

    BAN, UNBAN, ROLE, SCORE_ADD, SCORE_REMOVE, SCORE_RESET = "ban", "unban", "role", "score_add", "score_remove", "score_reset"
    USERNAME_RESET, DELETE, ANNOUNCE, PASSWORD = "username_reset", "delete", "announce", "password"
    ACTIONS = [
        (BAN, "Banned user"),
        (UNBAN, "Unbanned user"),
        (ROLE, "Changed role"),
        (SCORE_ADD, "Added points"),
        (SCORE_REMOVE, "Removed points"),
        (SCORE_RESET, "Reset points"),
        (USERNAME_RESET, "Allowed username change"),
        (PASSWORD, "Changed password"),
        (DELETE, "Deleted user"),
        (ANNOUNCE, "Announcement"),
    ]

    admin = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                              related_name="admin_actions_done")
    target = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                               related_name="admin_actions_received")
    # Copies of the emails, so the log still makes sense after an account is deleted.
    admin_label = models.CharField(max_length=254, blank=True)
    target_label = models.CharField(max_length=254, blank=True)
    action = models.CharField(max_length=20, choices=ACTIONS)
    details = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.admin_label} → {self.get_action_display()} → {self.target_label}"

    @classmethod
    def log(cls, admin, action, target=None, details=""):
        return cls.objects.create(
            admin=admin, admin_label=admin.email if admin else "",
            target=target, target_label=target.email if target else "",
            action=action, details=details[:500],
        )


class Announcement(models.Model):
    """A message from the admins shown at the top of every user's dashboard while active."""

    LEVELS = [("info", "Info"), ("success", "Good news"), ("warning", "Warning")]

    message = models.CharField(max_length=300)
    level = models.CharField(max_length=10, choices=LEVELS, default="info")
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.message[:60]


class PushSubscription(models.Model):
    """A browser/device where the user turned on notifications (Web Push)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="push_subscriptions")
    endpoint = models.URLField(max_length=1000, unique=True)
    p256dh = models.CharField(max_length=255)
    auth = models.CharField(max_length=255)
    user_agent = models.CharField(max_length=400, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_success_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user} · {self.device_name}"

    def as_subscription_info(self):
        return {"endpoint": self.endpoint, "keys": {"p256dh": self.p256dh, "auth": self.auth}}

    @property
    def device_name(self):
        """A friendly guess like 'Chrome on Android' from the browser's user agent."""
        ua = self.user_agent or ""
        if "Edg/" in ua:
            browser = "Edge"
        elif "OPR/" in ua or "Opera" in ua:
            browser = "Opera"
        elif "Firefox/" in ua:
            browser = "Firefox"
        elif "Chrome/" in ua:
            browser = "Chrome"
        elif "Safari/" in ua:
            browser = "Safari"
        else:
            browser = "Browser"
        if "Android" in ua:
            system = "Android"
        elif "iPhone" in ua or "iPad" in ua:
            system = "iPhone/iPad"
        elif "Windows" in ua:
            system = "Windows"
        elif "Mac OS X" in ua or "Macintosh" in ua:
            system = "Mac"
        elif "Linux" in ua:
            system = "Linux"
        else:
            system = "unknown device"
        return f"{browser} on {system}"

    @property
    def is_phone(self):
        ua = self.user_agent or ""
        return any(word in ua for word in ("Android", "iPhone", "iPad", "Mobile"))


class UserAchievement(models.Model):
    """An achievement a user has unlocked (definitions live in Manager/achievements.py)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="achievements")
    code = models.CharField(max_length=50)
    unlocked_at = models.DateTimeField(auto_now_add=True)
    seen = models.BooleanField(default=False)  # False until the unlock animation was shown

    class Meta:
        ordering = ["-unlocked_at"]
        constraints = [models.UniqueConstraint(fields=["user", "code"], name="unique_user_achievement")]

    def __str__(self):
        return f"{self.user} · {self.code}"

    @property
    def definition(self):
        from .achievements import BY_CODE
        return BY_CODE.get(self.code)
