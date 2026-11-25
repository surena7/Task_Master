from django import forms
from Manager.models import Task, Tag
from django.utils import timezone
from django.db import models
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from .validators import CustomPasswordValidator
from .models import CustomUser, Goal, RecurringTasks


class TaskForm(forms.ModelForm):
    class Meta:
        model = Task
        fields = ["title", "priority", "description", "tags", "due_date", "start_date",
                  "reminder_date", "reminder_type", "reminder_enabled", "finished"]
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control", "placeholder": "Task Title"}),
            "description": forms.Textarea(attrs={"class": "form-control", "placeholder": "A Description For Your Task ...", "rows": 4}),
            "priority": forms.Select(attrs={"class": "form-select"}),
            "start_date": forms.DateTimeInput(attrs={"class": "form-control", "type": "datetime-local"}),
            "due_date": forms.DateTimeInput(attrs={"class": "form-control", "type": "datetime-local"}),
            "reminder_date": forms.DateTimeInput(attrs={"class": "form-control", "type": "datetime-local"}),
            "reminder_enabled": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "reminder_type": forms.Select(attrs={"class": "form-select"}),
            "finished": forms.CheckboxInput(attrs={"class": "form-check"}),
            "tags": forms.SelectMultiple(attrs={"class": "form-select"}),
        }

    def clean_due_date(self):
        due_date = self.cleaned_data.get("due_date")
        if due_date and due_date < timezone.now():
            raise forms.ValidationError("DueDate Can't Be In The Past!")
        return due_date

    def clean_reminder_date(self):
        reminder_date = self.cleaned_data.get("reminder_date")
        due_date = self.cleaned_data.get("due_date")
        reminder_type = self.cleaned_data.get("reminder_type")
        reminder_enabled = self.cleaned_data.get("reminder_enabled")

        if reminder_enabled and reminder_type == "custom":
            if not reminder_date:
                raise forms.ValidationError("You Have To Set A Reminder Date!")
            if due_date and reminder_date > due_date:
                raise forms.ValidationError("Reminder Date Can't Be After Due Date!")
            if reminder_date < timezone.now():
                raise forms.ValidationError("Reminder Date Can't Be In The Past!")
        elif reminder_enabled and reminder_type != "custom":
            return None
        return reminder_date

    def clean(self):
        cleaned_data = super().clean()
        reminder_enabled = cleaned_data.get("reminder_enabled")
        reminder_type = cleaned_data.get("reminder_type")
        if reminder_enabled and reminder_type == "none":
            raise forms.ValidationError("Please Select A Reminder Type!")
        return cleaned_data


class TagsForm(forms.ModelForm):
    class Meta:
        model = Tag
        fields = ["name", "color"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "Tag Name"}),
            "color": forms.TextInput(attrs={"class": "form-control", "type": "color"})
        }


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
        widget=forms.Select(attrs={"class": "form-select"})
    )
    reminder_filter = forms.ChoiceField(
        choices=[
            ("", "All Tasks"),
            ("enabled", "Reminder Enabled"),
            ("disabled", "Reminder Disabled")
        ],
        required=False,
        widget=forms.Select(attrs={"class": "form-select"})
    )
    status_filter = forms.ChoiceField(
        choices=[
            ("", "All Tasks"),
            ("completed", "Completed"),
            ("pending", "Pending")
        ],
        required=False,
        widget=forms.Select(attrs={"class": "form-select"})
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

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]
        # The username is generated in CustomUser.save()
        if commit:
            user.save()
        return user


class CustomLoginForm(AuthenticationForm):
    username = forms.EmailField(
        widget=forms.EmailInput(attrs={"class": "form-control", "placeholder": "Your Email Address"}),
        label="Email"
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={"class": "form-control", "placeholder": "Your Password"}),
        label="Password"
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.update({"autofocus": True})
