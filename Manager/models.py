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
        ("1", "📋 Neither"),
        ("2", "⏰ Urgent, not important"),
        ("3", "🗂️ Neither urgent nor important"),
        ("4", "📌 Important, not urgent"),
        ("5", "⚡ Urgent & Important"),
    )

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
    due_date = models.DateTimeField(db_index=True, verbose_name="Due Date")
    start_date = models.DateTimeField(null=True, blank=True)
    reminder_enabled = models.BooleanField(default=False)
    reminder_type = models.CharField(max_length=30, choices=REMINDER_OPTIONS, default="none")
    reminder_date = models.DateTimeField(null=True, blank=True)
    reminder_sent = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    estimated_minutes = models.PositiveIntegerField(null=True, blank=True)
    spent_minutes = models.PositiveIntegerField(default=0)
    parent_task = models.ForeignKey("self" , on_delete=models.SET_NULL , null=True , blank=True , related_name="child_task")
    # The repeat schedule this task was created from (None for normal tasks).
    recurring_series = models.ForeignKey("RecurringTasks", on_delete=models.SET_NULL, null=True, blank=True, related_name="instances")

    def save(self, *args, **kwargs):
        if self.finished and not self.completed_at:
            self.completed_at = timezone.now()
        super().save(*args, **kwargs)

    def needs_reminder(self):
        if not self.reminder_enabled or self.reminder_sent or self.finished:
            return False

        now = timezone.now()
        if self.reminder_type == "custom" and self.reminder_date:
            return now >= self.reminder_date
        if self.reminder_type == "before" and self.due_date:
            reminder_time = self.due_date - timezone.timedelta(hours=1)
            return now >= reminder_time
        if self.reminder_type == "on_time" and self.due_date:
            return now >= self.due_date
        return False

    def reminder_mark_sent(self):
        self.reminder_sent = True
        self.save(update_fields=["reminder_sent"]) 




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

    def copy_tags_from(self, task):
        self.tags.set(task.tags.all())

    def latest_instance(self):
        return self.instances.order_by("-due_date", "-pk").first()

    # ---------- creating occurrences ----------

    def create_instance(self, due):
        reminder_type = self.reminder_type
        if reminder_type == "custom":
            # A custom reminder date can't be repeated, so remind 1 hour before instead.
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
        start_of_tomorrow = cls.appear_at(now) + timedelta(days=1)
        qs = cls.objects.filter(
            is_active=True,
            next_occurrence__isnull=False,
            next_occurrence__lt=start_of_tomorrow,
        )
        if user is not None:
            qs = qs.filter(user=user)
        created = []
        for rec in qs:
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
    
    
        
    
    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []

    objects = CustomUserManager()
    
    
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

    def change_username(self, new_username):
        if not self.can_change_username:
            raise ValueError("You cannot change your username anymore!")
        if CustomUser.objects.filter(username=new_username).exclude(pk=self.pk).exists():
            raise ValueError("This username is already taken!")
        if len(new_username) < 3:
            raise ValueError("Username must be at least 3 characters!")
        if len(new_username) > 150:
            raise ValueError("Username must be less than 150 characters!")
        self.username = new_username
        self.can_change_username = False
        self.username_changed_at = timezone.now()
        self.save()

    def __str__(self):
        return self.email