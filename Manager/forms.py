from django import forms
from Manager.models import Task, Tag
from django.utils import timezone
from django.db import models
from django.contrib.auth.forms import (UserCreationForm, AuthenticationForm, PasswordChangeForm,
                                       PasswordResetForm, SetPasswordForm)
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from .validators import CustomPasswordValidator
from .models import Announcement, CustomUser, Goal, RecurringTasks


class TaskForm(forms.ModelForm):
    # One simple menu instead of three reminder fields; mapped onto the model in save().
    reminder = forms.ChoiceField(
        choices=Task.REMINDER_PRESETS, required=False, initial="none", label="Reminder",
        widget=forms.Select(attrs={"class": "form-select", "data-reminder-select": ""}),
        help_text="You'll get a notification on every device where you turned reminders on.",
    )

    class Meta:
        model = Task
        # "finished" is not editable here: completing goes through the check button,
        # which also awards points, the streak and achievements.
        fields = ["title", "priority", "description", "tags", "due_date", "reminder", "reminder_date",
                  "start_date", "estimated_minutes", "parent_task"]
        labels = {
            "due_date": "Due date & time",
            "reminder_date": "Remind me at",
            "start_date": "Start date (optional)",
            "estimated_minutes": "Estimated time in minutes (optional)",
            "parent_task": "Subtask of (optional)",
        }
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control", "placeholder": "Task Title"}),
            "description": forms.Textarea(attrs={"class": "form-control", "placeholder": "A Description For Your Task ...", "rows": 4}),
            "priority": forms.Select(attrs={"class": "form-select"}),
            "start_date": forms.DateTimeInput(attrs={"class": "form-control", "type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "due_date": forms.DateTimeInput(attrs={"class": "form-control", "type": "datetime-local", "data-dtp-future": ""}, format="%Y-%m-%dT%H:%M"),
            "reminder_date": forms.DateTimeInput(attrs={"class": "form-control", "type": "datetime-local", "data-reminder-date": "", "data-dtp-future": ""}, format="%Y-%m-%dT%H:%M"),
            "tags": forms.SelectMultiple(attrs={"class": "form-select"}),
            "estimated_minutes": forms.NumberInput(attrs={"class": "form-control", "min": 1, "max": 100000, "step": 5,
                                                          "placeholder": "e.g. 45"}),
            "parent_task": forms.Select(attrs={"class": "form-select"}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        # Only offer the user's own tags.
        owner = user or (self.instance.user if self.instance.pk else None)
        self.fields["tags"].queryset = Tag.objects.filter(user=owner) if owner else Tag.objects.none()
        # A task can be a subtask of one of the user's open tasks (never of itself or of its own subtasks).
        parents = Task.objects.filter(user=owner, finished=False) if owner else Task.objects.none()
        if self.instance.pk:
            parents = parents.exclude(pk__in=self.instance.subtree_ids())
            if self.instance.parent_task_id:   # keep the current parent selectable even if it is finished
                parents = parents | Task.objects.filter(pk=self.instance.parent_task_id)
        self.fields["parent_task"].queryset = parents.order_by("due_date")
        self.fields["parent_task"].empty_label = "— Not a subtask —"
        self.fields["estimated_minutes"].validators += [MinValueValidator(1), MaxValueValidator(100000)]
        # Show the task's current reminder in the menu.
        task = self.instance
        if task.pk and task.reminder_enabled and task.reminder_type != "none":
            if task.reminder_type in ("custom", "on_time"):
                current = task.reminder_type
            else:
                current = str(task.reminder_offset_minutes)
                if current not in dict(Task.REMINDER_PRESETS):
                    # An unusual offset (e.g. copied from a repeat schedule): keep it selectable.
                    choices = list(self.fields["reminder"].choices)
                    choices.insert(-1, (current, f"{task.reminder_offset_minutes} minutes before"))
                    self.fields["reminder"].choices = choices
            self.initial["reminder"] = current

    def _due_date_changed(self, due_date):
        """The form shows minutes only, so a due date within the same minute counts as unchanged."""
        original = self.instance.due_date if self.instance.pk else None
        if original is None or due_date is None:
            return True
        return abs((due_date - original).total_seconds()) >= 60

    def clean_due_date(self):
        due_date = self.cleaned_data.get("due_date")
        # Only check a due date the user actually changed, so overdue tasks can still be edited.
        if due_date and due_date < timezone.now() and self._due_date_changed(due_date):
            raise forms.ValidationError("The due date can't be in the past.")
        if due_date and not self._due_date_changed(due_date):
            due_date = self.instance.due_date  # keep the exact original time
        return due_date

    def clean(self):
        cleaned = super().clean()
        choice = cleaned.get("reminder") or "none"
        due_date = cleaned.get("due_date")
        reminder_date = cleaned.get("reminder_date")
        now = timezone.now()
        reminder_changed = bool({"reminder", "reminder_date"} & set(self.changed_data)) or self._due_date_changed(due_date)

        if choice == "custom":
            if not reminder_date:
                self.add_error("reminder_date", "Pick the date and time for your reminder.")
            elif due_date and reminder_date > due_date:
                self.add_error("reminder_date", "The reminder can't be after the due date.")
            elif reminder_date < now and reminder_changed:
                self.add_error("reminder_date", "That time has already passed.")
        else:
            cleaned["reminder_date"] = None
            if choice not in ("none", "on_time") and due_date and reminder_changed:
                remind_at = due_date - timezone.timedelta(minutes=int(choice))
                if remind_at < now:
                    self.add_error("reminder", "That reminder time has already passed. Pick a shorter time before the due date.")
        return cleaned

    def save(self, commit=True):
        task = super().save(commit=False)
        choice = self.cleaned_data.get("reminder") or "none"
        task.reminder_enabled = choice != "none"
        if choice in ("none", "custom", "on_time"):
            task.reminder_type = choice
        else:
            task.reminder_type = "before"
            task.reminder_offset_minutes = int(choice)
        if commit:
            task.save()
            self.save_m2m()
        return task


class TagsForm(forms.ModelForm):
    class Meta:
        model = Tag
        fields = ["name", "color"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "Tag Name"}),
            "color": forms.TextInput(attrs={"class": "form-control", "type": "color"})
        }

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if not name:
            raise forms.ValidationError("Give the tag a name.")
        # The database allows one tag per name per user; say so nicely instead of crashing.
        if self.user and Tag.objects.filter(user=self.user, name__iexact=name).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError(f"You already have a tag called '{name}'.")
        return name


class TaskFilterForm(forms.Form):
    FILTER_CHOICES = [
        ("all", "All"),
        ("today", "Today"),
        ("tomorrow", "Tomorrow"),
        ("this week", "This Week"),
        ("overdue", "Overdue"),
    ]

    date_filter = forms.ChoiceField(
        choices=FILTER_CHOICES,
        required=False,
        widget=forms.Select(attrs={"class": "form-select"})
    )
    priority_filter = forms.ChoiceField(
        choices=[("", "All Priorities")] + list(Task.PRIORITY),
        required=False,
        widget=forms.Select(attrs={"class": "form-select"})
    )
    tag_filter = forms.ModelChoiceField(
        queryset=Tag.objects.none(),
        required=False,
        empty_label="All Tags",
        widget=forms.Select(attrs={"class": "form-select"})
    )
    reminder_filter = forms.ChoiceField(
        choices=[
            ("", "Any Reminder"),
            ("enabled", "With Reminder"),
            ("disabled", "Without Reminder")
        ],
        required=False,
        widget=forms.Select(attrs={"class": "form-select"})
    )
    status_filter = forms.ChoiceField(
        choices=[
            ("", "Any Status"),
            ("completed", "Completed"),
            ("pending", "Pending")
        ],
        required=False,
        widget=forms.Select(attrs={"class": "form-select"})
    )
    sort = forms.ChoiceField(
        choices=[
            ("due_date", "Sort: Due date"),
            ("priority", "Sort: Priority"),
            ("created", "Sort: Newest first"),
            ("title", "Sort: Title (A–Z)"),
        ],
        required=False,
        widget=forms.Select(attrs={"class": "form-select", "aria-label": "Sort tasks"})
    )
    q = forms.CharField(
        required=False, max_length=100,
        widget=forms.TextInput(attrs={"class": "form-control filter-search", "type": "search",
                                      "placeholder": "Search tasks…", "aria-label": "Search tasks"})
    )

    def __init__(self, *args, **kwargs):
        user = kwargs.pop("user", None)
        super().__init__(*args, **kwargs)
        if user:
            self.fields["tag_filter"].queryset = Tag.objects.filter(
                models.Q(user=user) | models.Q(user__isnull=True)
            )


class GoalForm(forms.ModelForm):
    class Meta:
        model = Goal
        fields = [
            'title', 'status', 'priority', 'description',
            'tag', 'start_date', 'due_date', 'progress_percentage'
        ]
        labels = {"start_date": "Start date", "due_date": "Due date", "tag": "Tags",
                  "progress_percentage": "Progress"}
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Goal title...'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
            'priority': forms.Select(attrs={'class': 'form-select'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Description...'}),
            'tag': forms.SelectMultiple(attrs={'class': 'form-select'}),
            'start_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'due_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'progress_percentage': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': 0,
                'max': 100,
                'placeholder': '0-100'
            }),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        if user:
            self.fields['tag'].queryset = Tag.objects.filter(user=user)

    def clean(self):
        cleaned = super().clean()
        start, due = cleaned.get("start_date"), cleaned.get("due_date")
        if start and due and due < start:
            self.add_error("due_date", "The due date can't be before the start date.")
        return cleaned





class RecurringTaskForm(forms.ModelForm):
    WEEK_DAY_CHOICES = [
        (1, "Monday"), (2, "Tuesday"), (3, "Wednesday"),
        (4, "Thursday"), (5, "Friday"), (6, "Saturday"), (7, "Sunday"),
    ]
    MONTH_DAY_CHOICES = [(i, f"Day {i}") for i in range(1, 32)]

    # TypedChoiceField so the values are real integers (the schedule maths needs ints).
    week_days = forms.TypedChoiceField(
        choices=[("", "— Same weekday as the task —")] + WEEK_DAY_CHOICES,
        coerce=int, empty_value=None,
        required=False,
        widget=forms.Select(attrs={"class": "form-select", "id": "id_week_days"}),
    )
    month_days = forms.TypedChoiceField(
        choices=[("", "— Same day as the task —")] + MONTH_DAY_CHOICES,
        coerce=int, empty_value=None,
        required=False,
        widget=forms.Select(attrs={"class": "form-select", "id": "id_month_days"}),
    )

    class Meta:
        model = RecurringTasks
        fields = ["repeat_cycle", "custom_repeat_cycle", "week_days",
                  "month_days", "end_of_the_cycle", "is_active"]
        widgets = {
            "repeat_cycle": forms.Select(attrs={"class": "form-select", "id": "id_repeat_cycle"}),
            "custom_repeat_cycle": forms.NumberInput(attrs={
                "class": "form-control", "min": 1, "max": 365,
                "id": "id_custom_repeat_cycle",
            }),
            "end_of_the_cycle": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

  
    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop("user", None)
        super().__init__(*args, **kwargs)   # initial

    def clean_end_of_the_cycle(self):
        end = self.cleaned_data.get("end_of_the_cycle")
        if end and end < timezone.localdate():
            raise forms.ValidationError("The end of the cycle can't be in the past.")
        return end

    def clean(self):
        cleaned = super().clean()
        cycle = cleaned.get("repeat_cycle")
        # Only keep the day option that belongs to the chosen cycle.
        if cycle != "weekly":
            cleaned["week_days"] = None
        if cycle != "monthly":
            cleaned["month_days"] = None
        if not cleaned.get("custom_repeat_cycle"):
            cleaned["custom_repeat_cycle"] = 1
        return cleaned




# ---------- Register / Login Forms ----------

class CustomRegisterForm(UserCreationForm):
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={"class": "form-control", "placeholder": "example@email.com", "autofocus": True}),
        label="Email Address"
    )
    password1 = forms.CharField(
        required=True,
        widget=forms.PasswordInput(attrs={"class": "form-control", "placeholder": "Password"}),
        label="Password",
        help_text=CustomPasswordValidator().get_help_text()
    )
    password2 = forms.CharField(
        required=True,
        widget=forms.PasswordInput(attrs={"class": "form-control", "placeholder": "Your Password Again"}),
        label="Password Repeat"
    )

    class Meta:
        model = CustomUser
        fields = ["email"]  # Only email; password1 and password2 are not model fields

    def clean_password1(self):
        password = self.cleaned_data.get("password1")
        validator = CustomPasswordValidator()
        email = self.cleaned_data.get("email")
        temp_user = CustomUser(email=email) if email else None
        validator.validate(password, user=temp_user)
        return password

    def validate_password_for_user(self, user, password_field_name="password2"):
        # Django checks the password rules again on "Password Repeat", which showed every
        # rule error twice. clean_password1 already checked them; only re-check (on the
        # first field) when that passed, now that the user's details are filled in.
        if "password1" in self.errors:
            return
        super().validate_password_for_user(user, password_field_name="password1")

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]
        # The username is generated in CustomUser.save()
        if commit:
            user.save()
        return user


class ResetPasswordForm(PasswordResetForm):
    """'Forgot password?' form with the same look as the login page.

    Django's own form swallows sending errors (it only logs them), so a broken mail
    setup would show "Check your email" while nothing is sent. This one remembers the
    failure so the page can say so.
    """
    email = forms.EmailField(
        label="Email", max_length=254,
        widget=forms.EmailInput(attrs={"placeholder": "Your Email Address", "autocomplete": "email", "autofocus": True}),
    )
    send_failed = False

    def send_mail(self, subject_template_name, email_template_name, context, from_email, to_email,
                  html_email_template_name=None):
        import logging
        from django.core.mail import EmailMultiAlternatives
        from django.template import loader
        subject = "".join(loader.render_to_string(subject_template_name, context).splitlines())
        message = EmailMultiAlternatives(subject, loader.render_to_string(email_template_name, context),
                                         from_email, [to_email])
        if html_email_template_name:
            message.attach_alternative(loader.render_to_string(html_email_template_name, context), "text/html")
        try:
            message.send()
        except Exception:
            self.send_failed = True
            logging.getLogger("Manager.email").exception(
                "Could not send the password reset email (user id %s). Check the mail settings "
                "with: python manage.py send_test_email you@example.com", context["user"].pk)


class NewPasswordForm(SetPasswordForm):
    """Choose a new password (from the emailed link)."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["new_password1"].widget.attrs.update({"placeholder": "New password", "autofocus": True})
        self.fields["new_password2"].widget.attrs.update({"placeholder": "Repeat the new password"})
        self.fields["new_password1"].help_text = ""
        self.fields["new_password2"].label = "Repeat new password"


class CustomLoginForm(AuthenticationForm):
    username = forms.EmailField(
        widget=forms.EmailInput(attrs={"class": "form-control", "placeholder": "Your Email Address"}),
        label="Email"
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={"class": "form-control", "placeholder": "Your Password"}),
        label="Password"
    )

    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": "Invalid email or password.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.update({"autofocus": True})

    def clean(self):
        try:
            return super().clean()
        except ValidationError:
            # Django rejects banned (inactive) accounts as a normal failed login.
            # If the password is right, tell them the account is suspended instead.
            email = self.cleaned_data.get("username")
            password = self.cleaned_data.get("password")
            user = CustomUser.objects.filter(email__iexact=email).first() if email else None
            if user and not user.is_active and password and user.check_password(password):
                reason = f" Reason: {user.ban_reason}" if user.ban_reason else ""
                raise ValidationError(
                    f"Your account has been suspended by an administrator.{reason}", code="banned",
                )
            raise


# ---------- Admin control panel forms ----------

class BanForm(forms.Form):
    reason = forms.CharField(
        max_length=300, required=False,
        widget=forms.TextInput(attrs={"placeholder": "Reason (shown to the user when they try to log in)"}),
    )


class RoleForm(forms.Form):
    role = forms.ChoiceField(choices=CustomUser.ROLE_CHOICES)


class ScoreForm(forms.Form):
    OPERATIONS = [("add", "Add points"), ("remove", "Remove points"), ("reset", "Reset to 0")]
    operation = forms.ChoiceField(choices=OPERATIONS)
    amount = forms.IntegerField(min_value=1, max_value=100000, required=False,
                                widget=forms.NumberInput(attrs={"placeholder": "Points"}))
    reason = forms.CharField(max_length=200, required=False,
                             widget=forms.TextInput(attrs={"placeholder": "Reason (optional)"}))

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("operation") in ("add", "remove") and not cleaned.get("amount"):
            self.add_error("amount", "Enter how many points.")
        return cleaned


class DeleteUserForm(forms.Form):
    confirm_email = forms.CharField(
        widget=forms.TextInput(attrs={"placeholder": "Type the user's email to confirm", "autocomplete": "off"}),
    )

    def __init__(self, *args, target=None, **kwargs):
        self.target = target
        super().__init__(*args, **kwargs)

    def clean_confirm_email(self):
        value = self.cleaned_data["confirm_email"].strip()
        if self.target is None or value.lower() != self.target.email.lower():
            raise forms.ValidationError("The email doesn't match, so the account was not deleted.")
        return value


class AnnouncementForm(forms.ModelForm):
    class Meta:
        model = Announcement
        fields = ["message", "level"]
        widgets = {
            "message": forms.TextInput(attrs={"placeholder": "Message shown at the top of every dashboard"}),
        }


# ---------- Profile forms (the logged-in user editing their own account) ----------

class ProfileDetailsForm(forms.ModelForm):
    class Meta:
        model = CustomUser
        fields = ["first_name", "last_name"]
        labels = {"first_name": "First name", "last_name": "Last name"}
        widgets = {
            "first_name": forms.TextInput(attrs={"placeholder": "First name", "autocomplete": "given-name"}),
            "last_name": forms.TextInput(attrs={"placeholder": "Last name", "autocomplete": "family-name"}),
        }

    def clean_first_name(self):
        return self.cleaned_data["first_name"].strip()

    def clean_last_name(self):
        return self.cleaned_data["last_name"].strip()


class UsernameChangeForm(forms.Form):
    username = forms.CharField(
        label="New username", max_length=CustomUser.USERNAME_MAX,
        widget=forms.TextInput(attrs={"placeholder": "New username", "autocomplete": "username"}),
    )

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        problem = self.user.username_problem(username)
        if problem:
            raise forms.ValidationError(problem)
        return username


class EmailChangeForm(forms.Form):
    email = forms.EmailField(label="New email", widget=forms.EmailInput(attrs={"placeholder": "New email address", "autocomplete": "email"}))
    current_password = forms.CharField(
        label="Current password",
        widget=forms.PasswordInput(attrs={"placeholder": "Your current password", "autocomplete": "current-password"}),
    )

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_email(self):
        email = CustomUser.objects.normalize_email(self.cleaned_data["email"].strip())
        if email.lower() == self.user.email.lower():
            raise forms.ValidationError("That is already your email.")
        if CustomUser.objects.filter(email__iexact=email).exclude(pk=self.user.pk).exists():
            raise forms.ValidationError("This email is already registered.")
        return email

    def clean_current_password(self):
        password = self.cleaned_data["current_password"]
        if not self.user.check_password(password):
            raise forms.ValidationError("Your current password is not correct.")
        return password


class ProfilePasswordForm(PasswordChangeForm):
    """Django's password change form (old password + new twice, site password rules)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["old_password"].widget.attrs.update({"placeholder": "Current password", "autofocus": False})
        self.fields["new_password1"].widget.attrs.update({"placeholder": "New password"})
        self.fields["new_password2"].widget.attrs.update({"placeholder": "Repeat new password"})
        self.fields["new_password1"].help_text = ""


class DeleteAccountForm(forms.Form):
    password = forms.CharField(
        label="Your password",
        widget=forms.PasswordInput(attrs={"placeholder": "Your password", "autocomplete": "current-password"}),
    )

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_password(self):
        password = self.cleaned_data["password"]
        if not self.user.check_password(password):
            raise forms.ValidationError("Your password is not correct, so your account was not deleted.")
        return password
