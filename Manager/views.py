from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import *
from django.urls import reverse_lazy
from django.utils import timezone
from django.db.models import Q, Count, Sum
from django.contrib import messages
from django.http import HttpResponse, JsonResponse
from Manager.models import Announcement, Task, Tag
from Manager.forms import *
from datetime import datetime, timedelta
from django.contrib.auth import login, authenticate
from django.contrib.auth.views import LoginView, PasswordResetView
from django.views.generic import CreateView
from .forms import CustomRegisterForm, CustomLoginForm
from django.contrib.auth import login
from django.http import HttpResponseRedirect
from django.db.models import Sum, F, Case, When, Value, IntegerField
from django.views.decorators.http import require_POST
from Manager.achievements import check_achievements


def sync_series_from_task(task):
    """When the newest task of a recurring series is edited, future occurrences use the new details."""
    series = task.recurring_series
    if series is None or series.latest_instance() != task:
        return
    series.copy_details_from(task)
    series.save()
    series.copy_tags_from(task)


def next_occurrence_text(series):
    if series is None:
        return ""
    if not series.is_active:
        return "Its repeat schedule is paused."
    if series.next_occurrence is None:
        return "Its repeat schedule has ended."
    when = timezone.localtime(series.next_occurrence).strftime("%b %d, %Y")
    return f"It will come back on {when}."







def nest_subtasks(tasks):
    """Put each subtask right after its parent (when the parent is in the list too).

    Keeps the chosen sort order for top-level tasks and for subtasks among themselves.
    Each task gets ``depth``: 0 for top-level tasks, 1 for their subtasks, and so on.
    """
    tasks = list(tasks)
    ids = {t.pk for t in tasks}
    children = {}
    roots = []
    for t in tasks:
        if t.parent_task_id in ids and t.parent_task_id != t.pk:
            children.setdefault(t.parent_task_id, []).append(t)
        else:
            roots.append(t)
    ordered, seen = [], set()

    def add(task, depth):
        if task.pk in seen:
            return
        seen.add(task.pk)
        task.depth = depth
        ordered.append(task)
        for child in children.get(task.pk, []):
            add(child, depth + 1)

    for t in roots:
        add(t, 0)
    for t in tasks:   # safety net: anything left over (should not happen) is still shown
        add(t, 0)
    return ordered


class TaskListView(LoginRequiredMixin, ListView):
    model = Task
    template_name = "Manager/dashboard.html"
    context_object_name = "tasks"
    login_url = 'Manager:login'

    def get_queryset(self):
        queryset = Task.objects.filter(user=self.request.user).select_related('recurring_series', 'parent_task').prefetch_related('tags')
        # How many subtasks each task has, and how many are done ("2/3 subtasks").
        queryset = queryset.annotate(
            sub_total=Count("child_task", distinct=True),
            sub_done=Count("child_task", filter=Q(child_task__finished=True), distinct=True),
        )
        now = timezone.now()

        
        date_filter = self.request.GET.get("date_filter")
        # "Today" is the user's calendar day (their time zone), not the server's.
        today = timezone.localdate()
        if date_filter == "today":
            queryset = queryset.filter(due_date__date=today)
        elif date_filter == "tomorrow":
            tomorrow = today + timedelta(days=1)
            queryset = queryset.filter(due_date__date=tomorrow)
        elif date_filter == "this week":
            start_week = today - timedelta(days=today.weekday())
            end_week = start_week + timedelta(days=6)
            queryset = queryset.filter(due_date__date__range=[start_week, end_week])
        elif date_filter == "overdue":
            queryset = queryset.filter(due_date__lt=now, finished=False)

       
        priority_filter = self.request.GET.get("priority_filter")
        if priority_filter:
            queryset = queryset.filter(priority=priority_filter)

    
        tag_filter = (self.request.GET.get("tag_filter") or "").strip()
        if tag_filter.isdigit():   # anything else (a typo in the address) would crash the query
            queryset = queryset.filter(tags__id=tag_filter)

        
        reminder_filter = self.request.GET.get("reminder_filter")
        if reminder_filter == "enabled":
            queryset = queryset.filter(reminder_enabled=True)
        elif reminder_filter == "disabled":
            queryset = queryset.filter(reminder_enabled=False)

        
        status_filter = self.request.GET.get("status_filter")
        if status_filter == "completed":
            queryset = queryset.filter(finished=True)
        elif status_filter == "pending":
            queryset = queryset.filter(finished=False)

        
        search = (self.request.GET.get("q") or "").strip()
        if search:
            queryset = queryset.filter(Q(title__icontains=search) | Q(description__icontains=search))

        sort_by = self.request.GET.get("sort", "due_date")
        if sort_by == "priority":
            # Most important first (the stored codes aren't in importance order).
            rank = Case(*[When(priority=code, then=Value(r)) for code, r in Task.PRIORITY_RANK.items()],
                        default=Value(9), output_field=IntegerField())
            queryset = queryset.order_by(rank, "due_date")
        elif sort_by == "created":
            queryset = queryset.order_by("-created_at")
        elif sort_by == "title":
            queryset = queryset.order_by("title")
        else:
            queryset = queryset.order_by("due_date")

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user

        
        context["form"] = TaskFilterForm(self.request.GET, user=user)
        context["tasks"] = nest_subtasks(context["tasks"])
        # True when a search or filter is narrowing the list (changes the empty-list message).
        filter_keys = ("q", "priority_filter", "tag_filter", "reminder_filter", "status_filter")
        context["filtering"] = any((self.request.GET.get(k) or "").strip() for k in filter_keys) or \
            self.request.GET.get("date_filter", "all") not in ("", "all")

        
        context["tags"] = Tag.objects.filter(user=user)

        
        tasks = Task.objects.filter(user=user)
        context["total_tasks"] = tasks.count()
        context["completed_tasks"] = tasks.filter(finished=True).count()
        context["pending_tasks"] = tasks.filter(finished=False).count()
        context["overdue_tasks"] = tasks.filter(
            finished=False,
            due_date__lt=timezone.now()
        ).count()

        
        context["goals"] = Goal.objects.filter(user=user)[:5]

        # Messages posted by admins from the control panel.
        context["announcements"] = Announcement.objects.filter(is_active=True)[:3]

        
        # Active series first (soonest next occurrence first), then paused/ended ones.
        context["recurring_tasks"] = RecurringTasks.objects.filter(user=user).order_by(
            "-is_active", F("next_occurrence").asc(nulls_last=True)
        )

        
        show_form = self.request.GET.get("show_form") == "1"
        edit_pk = (self.request.GET.get("edit") or "").strip()
        if not edit_pk.isdigit():
            edit_pk = None

        if hasattr(self, '_task_form'):
            context["task_form"] = self._task_form
        else:
            context["task_form"] = TaskForm(user=user)
        context["edit_task"] = None   # set below when editing

        if edit_pk and not hasattr(self, '_task_form'):
            try:
                task = Task.objects.get(pk=edit_pk, user=user)
                context["edit_task"] = task
                context["task_form"] = TaskForm(instance=task, user=user)
                show_form = True
            except Task.DoesNotExist:
                pass

        # "Add subtask" on a task's page opens the form with that task chosen as the parent.
        parent_pk = self.request.GET.get("parent")
        if show_form and not edit_pk and not hasattr(self, '_task_form') and parent_pk and parent_pk.isdigit():
            if Task.objects.filter(pk=parent_pk, user=user).exists():
                context["task_form"] = TaskForm(user=user, initial={"parent_task": int(parent_pk)})

        context["show_form"] = show_form
        context["now"] = timezone.now()

        show_tag_form = self.request.GET.get("show_tag_form") == "1"
        context["show_tag_form"] = show_tag_form
        context["tag_form"] = TagsForm()

        return context

    def post(self, request, *args, **kwargs):
        task_id = (request.POST.get("task_id") or "").strip()

        if task_id:
            task = Task.objects.filter(pk=task_id, user=request.user).first() if task_id.isdigit() else None
            if task is None:
                messages.error(request, "❌ Task not found!")
                return redirect("Manager:dashboard")
            form = TaskForm(request.POST, instance=task, user=request.user)
        else:
            title = (request.POST.get("title") or "").strip()[:Task._meta.get_field("title").max_length]
            # Quick add: only a title was sent (no full form), so use sensible defaults.
            if title and "due_date" not in request.POST:
                task = Task.objects.create(
                    title=title,
                    user=request.user,
                    priority="3",
                    due_date=timezone.now() + timedelta(days=3),
                    reminder_enabled=False,
                    reminder_type="none"
                )
                messages.success(request, f"✅ Task '{title}' was created successfully!")
                return redirect("Manager:dashboard")
            form = TaskForm(request.POST, user=request.user)

        if form.is_valid():
            task = form.save(commit=False)
            task.user = request.user
            task.save()
            form.save_m2m()  # tags (the form only offers the user's own tags)

            sync_series_from_task(task)
            note = f" Reminder: {task.reminder_description.lower()}." if task.reminder_at else ""
            messages.success(request, f"✅ Task saved successfully!{note}")
            return redirect("Manager:dashboard")
        else:
            # Show the form again with its errors (a redirect would lose them).
            messages.error(request, "❌ The form has errors, please check the fields below.")
            self._task_form = form
            self.object_list = self.get_queryset()
            context = self.get_context_data()
            context["show_form"] = True
            context["edit_task"] = form.instance if task_id else None
            return self.render_to_response(context)
    
    def get(self , request , *args , **kwargs) :
        login_reward = request.user.daily_login_reward()
        if login_reward > 0 :
            messages.info(request , f"Here is your daily login reward: {login_reward} points!")
        # Bring back any recurring tasks whose scheduled day has arrived.
        new_tasks = RecurringTasks.spawn_due(user=request.user)
        # Unlock achievements reached since the last visit (goals, tags, rank, ...).
        check_achievements(request.user)
        if new_tasks:
            titles = ", ".join(f"'{t.title}'" for t in new_tasks)
            messages.info(request, f"🔁 Recurring task(s) are back on schedule: {titles}")
        return super().get(request , *args , **kwargs)
        
        
        

class TaskDetailView(LoginRequiredMixin, DetailView):
    model = Task
    template_name = "Manager/task-detail.html"
    context_object_name = "task"

    def get_queryset(self):
        return Task.objects.filter(user=self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["now"] = timezone.now()   # for the "Overdue" label
        context["subtasks"] = self.object.child_task.order_by("finished", "due_date")
        return context


# Quick buttons on the task page; a custom amount can be typed too.
LOG_TIME_MAX_MINUTES = 24 * 60


@login_required
@require_POST
def log_time(request, pk):
    """Add time spent on a task (or reset it to zero)."""
    task = get_object_or_404(Task, pk=pk, user=request.user)
    if request.POST.get("reset") == "1":
        task.spent_minutes = 0
        task.save(update_fields=["spent_minutes", "updated_at"])
        messages.info(request, "Time spent was reset to 0.")
        return redirect("Manager:task_detail", pk=task.pk)
    try:
        minutes = int(request.POST.get("minutes", ""))
    except ValueError:
        minutes = 0
    if not 1 <= minutes <= LOG_TIME_MAX_MINUTES:
        messages.error(request, f"Enter a number of minutes between 1 and {LOG_TIME_MAX_MINUTES}.")
        return redirect("Manager:task_detail", pk=task.pk)
    task.spent_minutes += minutes
    task.save(update_fields=["spent_minutes", "updated_at"])
    note = ""
    if task.over_estimate:
        note = f" That's more than your estimate of {task.estimated_display}."
    messages.success(request, f"Logged {Task.format_minutes(minutes)}. Total time spent: {task.spent_display}.{note}")
    return redirect("Manager:task_detail", pk=task.pk)


def _safe_next(request, fallback):
    """Go back to the page the button was on (only addresses on this site)."""
    from django.utils.http import url_has_allowed_host_and_scheme
    nxt = request.POST.get("next") or ""
    if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return nxt
    return fallback


@login_required
@require_POST
def task_timer(request, pk):
    """Start or stop a task's stopwatch. Only one stopwatch runs at a time."""
    task = get_object_or_404(Task, pk=pk, user=request.user)
    back = _safe_next(request, reverse_lazy("Manager:task_detail", kwargs={"pk": task.pk}))
    if task.timer_running:
        minutes, capped = task.stop_timer()
        note = f" (the stopwatch ran for over {Task.TIMER_MAX_MINUTES // 60} hours, so only that much was counted)" if capped else ""
        messages.success(request, f"⏱ Stopped. Added {Task.format_minutes(minutes)} to '{task.title}'{note}. "
                                  f"Total time spent: {task.spent_display}.")
    elif task.finished:
        messages.info(request, "This task is already done.")
    else:
        for other in Task.objects.filter(user=request.user, timer_started_at__isnull=False).exclude(pk=task.pk):
            minutes, _ = other.stop_timer()
            messages.info(request, f"⏱ Stopped the stopwatch on '{other.title}' (+{Task.format_minutes(minutes)}).")
        task.start_timer()
        messages.success(request, f"⏱ Stopwatch started for '{task.title}'. Click the clock again to stop it.")
    return redirect(back)


class TaskCreateView(LoginRequiredMixin, CreateView):
    model = Task
    form_class = TaskForm
    template_name = "Manager/task_form.html"
    success_url = reverse_lazy("Manager:dashboard")

    def form_valid(self, form):
        form.instance.user = self.request.user
        messages.success(self.request, "Task created successfully!")
        return super().form_valid(form)

    def form_invalid(self, form):
        messages.error(self.request, "Your information is invalid!")
        return super().form_invalid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = "Create New Task!"
        return context


class TaskUpdateView(LoginRequiredMixin, UpdateView):
    model = Task
    form_class = TaskForm
    template_name = "Manager/task_form.html"
    success_url = reverse_lazy("Manager:dashboard")

    def get_queryset(self):
        return Task.objects.filter(user=self.request.user)

    def get(self, request, *args, **kwargs):
        # Editing happens in the dashboard's task form (it has all the options).
        task = self.get_object()
        return redirect(f"{reverse_lazy('Manager:dashboard')}?edit={task.pk}")

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def form_valid(self, form):
        response = super().form_valid(form)
        sync_series_from_task(self.object)
        messages.success(self.request, "Task updated successfully!")
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = "Edit Task"
        return context


class TaskDeleteView(LoginRequiredMixin, DeleteView):
    model = Task
    template_name = "Manager/task_confirm_delete.html"
    success_url = reverse_lazy("Manager:dashboard")

    def get_queryset(self):
        return Task.objects.filter(user=self.request.user)

    def form_valid(self, form):
        # Django 4+ DeleteView calls form_valid() on POST, not delete().
        series = self.object.recurring_series
        response = super().form_valid(form)
        if series is not None:
            messages.success(self.request, "Task deleted. Its repeat schedule is kept. " + next_occurrence_text(series))
        else:
            messages.success(self.request, "Task deleted successfully!")
        return response


@login_required
def complete_task(request, pk):
    task = get_object_or_404(Task, pk=pk, user=request.user)

    if request.method == "POST":
        if not task.finished:
            # The daily visit bonus also counts when the first thing you do today is completing a task
            # (task_score() starts a new day too, which used to swallow this bonus).
            visit_bonus = request.user.daily_login_reward()
            if visit_bonus:
                messages.info(request, f"Here is your daily login reward: {visit_bonus} points!")

            first_time = not task.points_counted
            if task.timer_running:
                minutes, _ = task.stop_timer()
                messages.info(request, f"⏱ The stopwatch stopped and added {Task.format_minutes(minutes)}.")
            task.finished = True
            task.completed_at = timezone.now()
            task.points_counted = True
            task.save()
            if not first_time:
                # Completed, restored and completed again: no second round of points.
                messages.info(request, f"'{task.title}' is completed again. Its points were already counted the first time.")
            else:
                earned , bonus , today_count = request.user.task_score()
                if earned > 0 and bonus > 0 :
                    messages.success(request , f"You earned 5 points for this task and a 10-point bonus for completing 3 tasks today! Tasks completed today: {today_count}.")
                elif earned > 0 :
                    tasks_word = "task" if today_count == 1 else "tasks"
                    messages.success(request , f"You earned 5 points for completing this task. You have completed {today_count} {tasks_word} today!")
                else :
                    messages.info(request , f"You completed the task! Your daily limit is 50 points (10 tasks). After that you won't earn points for completing tasks, but you can still complete them. You have done {today_count} tasks today.")

                # Daily streak: the first completed task of the day keeps the flame burning.
                if request.user.record_streak_day():
                    days = request.user.current_streak
                    if days == 1:
                        messages.success(request, "🔥 You lit your streak flame! Complete a task tomorrow to grow it.")
                    else:
                        messages.success(request, f"🔥 {days}-day streak! Keep it going tomorrow.")

            if task.recurring_series_id:
                # The next occurrence is NOT created now; it appears on its scheduled day.
                messages.info(request, f"🔁 '{task.title}' is a recurring task. " + next_occurrence_text(task.recurring_series)
                              + " You can delete this finished copy; the schedule is kept.")
            check_achievements(request.user)

        else:
            messages.warning(request , "You have already completed this task!")

    return redirect("Manager:dashboard")


@login_required
def restore_task(request, pk):
    task = get_object_or_404(Task, pk=pk, user=request.user)
    if request.method == "POST":
        if task.finished:
            task.finished = False
            task.completed_at = None
            task.save()
            messages.success(request, f"Task '{task.title}' restored!")
        else:
            messages.error(request, "Task is not completed!")
        return redirect("Manager:dashboard")
    return redirect("Manager:dashboard")
            
            
            
            
            
class AddTagView(LoginRequiredMixin , CreateView) :
    model = Tag
    form_class = TagsForm
    template_name = "Manager/dashboard.html"
    success_url = reverse_lazy("Manager:dashboard")

    def get(self, request, *args, **kwargs):
        # The tag form lives in a window on the dashboard.
        return redirect(f"{reverse_lazy('Manager:dashboard')}?show_tag_form=1")

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user   # for the "you already have this tag" check
        return kwargs

    def form_valid(self , form) :
        form.instance.user = self.request.user
        name = form.cleaned_data.get("name")
        response = super().form_valid(form)
        messages.success(self.request , f"'{name}' has been created successfully!")    
        return HttpResponseRedirect(f"{reverse_lazy('Manager:dashboard')}")
    
    def form_invalid(self , form) :
        for errors in form.errors.values() :
            for error in errors :
                messages.error(self.request , str(error))
        return HttpResponseRedirect(f"{reverse_lazy('Manager:dashboard')}?show_tag_form=1")
            



class TagDeleteView(LoginRequiredMixin , DeleteView) :
    model = Tag
    success_url = reverse_lazy("Manager:dashboard")
    http_method_names = ["post"]   # deleted from the dashboard's button; there is no confirmation page

    def get_queryset(self) :
        return Tag.objects.filter(user=self.request.user)

    def form_valid(self, form):
        # Django 4+ DeleteView calls form_valid() on POST, not delete().
        name = self.object.name
        response = super().form_valid(form)
        messages.success(self.request , f"Tag '{name}' was deleted. Tasks that used it keep everything else.")
        return response
        
        

class GoalListView(LoginRequiredMixin, ListView):
    model = Goal
    template_name = 'Manager/goallist.html'
    context_object_name = 'goals'

    def get_queryset(self):
        return Goal.objects.filter(user=self.request.user)

    def get_context_data(self, **kwargs):
        # The stat cards on the Goals page (they always showed 0 before).
        from django.db.models import Avg
        context = super().get_context_data(**kwargs)
        goals = self.get_queryset()
        context["completed_goals"] = goals.filter(status="completed").count()
        context["in_progress_goals"] = goals.filter(status="in_progress").count()
        context["avg_progress"] = round(goals.aggregate(p=Avg("progress_percentage"))["p"] or 0)
        return context


class GoalCreateView(LoginRequiredMixin, CreateView):
    model = Goal
    form_class = GoalForm
    template_name = 'Manager/goal_form.html'
    success_url = reverse_lazy('Manager:goallist')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user  # Pass the user to the form
        return kwargs

    def form_valid(self, form):
        form.instance.user = self.request.user
        messages.success(self.request, 'Goal created successfully.')
        return super().form_valid(form)


class GoalUpdateView(LoginRequiredMixin, UpdateView):
    model = Goal
    form_class = GoalForm
    template_name = 'Manager/goal_form.html'
    success_url = reverse_lazy('Manager:goallist')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def get_queryset(self):
        return Goal.objects.filter(user=self.request.user)

    def form_valid(self, form):
        messages.success(self.request, 'Goal updated successfully.')
        return super().form_valid(form)


class GoalDeleteView(LoginRequiredMixin, DeleteView):
    model = Goal
    template_name = 'Manager/goal_delete.html'
    success_url = reverse_lazy('Manager:goallist')

    def get_queryset(self):
        return Goal.objects.filter(user=self.request.user)

    def form_valid(self, form):
        # Django 4+ DeleteView calls form_valid() on POST, not delete().
        response = super().form_valid(form)
        messages.success(self.request, 'Goal deleted successfully.')
        return response
    
    




def _schedule_series(rec):
    """Fill in default days and work out the next occurrence after the last one."""
    anchor = rec.last_occurrence or rec.next_occurrence
    if anchor is not None:
        local = timezone.localtime(anchor)
        if rec.repeat_cycle == "weekly" and not rec.week_days:
            rec.week_days = local.isoweekday()
        if rec.repeat_cycle == "monthly" and not rec.month_days:
            rec.month_days = local.day
    if rec.last_occurrence is not None:
        rec.next_occurrence = rec.get_next_occurrence(rec.last_occurrence)


class RecurringFormMixin(LoginRequiredMixin):
    model = RecurringTasks
    form_class = RecurringTaskForm
    template_name = "Manager/recurring_task.html"
    success_url = reverse_lazy("Manager:dashboard")

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def form_invalid(self, form):
        messages.error(self.request, "Please fix the issues below.")
        return super().form_invalid(form)

    def saved_message(self, rec):
        if not rec.is_active:
            return f"Repeat schedule for '{rec.title}' saved (paused)."
        if rec.next_occurrence is None:
            return f"Repeat schedule for '{rec.title}' saved, but it has no more occurrences before its end date."
        when = timezone.localtime(rec.next_occurrence).strftime("%b %d, %Y")
        return f"Repeat schedule for '{rec.title}' saved. The next one will appear on {when}."


class RecurringTaskCreateView(RecurringFormMixin, CreateView):
    """Make an existing task recurring. The task itself is the first occurrence."""

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        self.task = get_object_or_404(Task, pk=kwargs["task_pk"], user=request.user)
        if self.task.recurring_series_id:
            # Already recurring: edit the existing schedule instead of making a second one.
            return redirect("Manager:recurring_edit", pk=self.task.recurring_series_id)
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["task"] = self.task
        context["series_title"] = self.task.title
        return context

    def form_valid(self, form):
        task = self.task
        rec = form.save(commit=False)
        rec.user = self.request.user
        rec.copy_details_from(task)
        rec.last_occurrence = task.due_date
        _schedule_series(rec)
        rec.save()
        rec.copy_tags_from(task)
        task.recurring_series = rec
        task.save(update_fields=["recurring_series"])
        self.object = rec
        messages.success(self.request, self.saved_message(rec))
        return HttpResponseRedirect(self.get_success_url())


class RecurringTaskUpdateView(RecurringFormMixin, UpdateView):
    """Change, pause or resume a repeat schedule."""

    def get_queryset(self):
        return RecurringTasks.objects.filter(user=self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["series"] = self.object
        context["series_title"] = self.object.title
        return context

    def form_valid(self, form):
        rec = form.save(commit=False)
        _schedule_series(rec)
        rec.save()
        messages.success(self.request, self.saved_message(rec))
        return HttpResponseRedirect(self.get_success_url())


@login_required
@require_POST
def recurring_delete(request, pk):
    """Stop a repeat schedule for good. Existing tasks stay as normal tasks."""
    rec = get_object_or_404(RecurringTasks, pk=pk, user=request.user)
    title = rec.title
    rec.delete()
    messages.success(request, f"Repeat schedule for '{title}' was deleted. It won't come back again.")
    return redirect("Manager:dashboard")


class LeaderBoardView(LoginRequiredMixin, TemplateView):
    template_name = "Manager/LeaderBoard.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        check_achievements(user)

        if hasattr(user, "reset_daily_counters"):
            user.reset_daily_counters()

        active_users = CustomUser.objects.filter(is_active=True)
        # Ties are broken by who joined first, then by id, so every user has one exact place.
        top_ten_users = list(
            active_users.order_by("-scores", "date_joined", "id")[:10]
        )

        context["top_users"] = top_ten_users
        context["top_ten_users"] = top_ten_users
        context["top_1"] = top_ten_users[0] if len(top_ten_users) > 0 else None
        context["top_2"] = top_ten_users[1] if len(top_ten_users) > 1 else None
        context["top_3"] = top_ten_users[2] if len(top_ten_users) > 2 else None

        # The user's place uses the same order as the list: count everyone ranked above them.
        ranked_above = active_users.filter(
            Q(scores__gt=user.scores)
            | Q(scores=user.scores, date_joined__lt=user.date_joined)
            | Q(scores=user.scores, date_joined=user.date_joined, id__lt=user.id)
        ).count()
        user_rank = ranked_above + 1
        context["user_rank"] = user_rank

        total_users = active_users.count()
        context["total_users"] = total_users
        context["is_top_ten"] = any(u.id == user.id for u in top_ten_users)
        # Points needed to pass the current #10 (ties go to whoever joined first).
        if not context["is_top_ten"] and len(top_ten_users) == 10:
            context["points_to_top_ten"] = top_ten_users[-1].scores - user.scores + 1

        total_completed_tasks = (
            active_users.aggregate(s=Sum("total_completed_tasks"))["s"] or 0
        )
        context["total_completed_tasks"] = total_completed_tasks

        if total_users > 0:
            context["avg_tasks_per_user"] = round(total_completed_tasks / total_users, 1)
        else:
            context["avg_tasks_per_user"] = 0

        context["top_performer"] = top_ten_users[0] if top_ten_users else None
        return context

        
                    
                    
                    
                    
                    
    
    

    
    
    
    
#Register And Login



class RegisterView(CreateView) :
    form_class = CustomRegisterForm
    template_name = "registrations/signup.html"
    success_url = reverse_lazy("Manager:dashboard")

    def dispatch(self, request, *args, **kwargs):
        # Already logged in: no need to sign up again.
        if request.user.is_authenticated:
            return redirect("Manager:dashboard")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self , form) :
        # Save once and log in. (Calling super().form_valid() would save the form a second
        # time, re-hashing the password and logging the new user straight back out.)
        self.object = user = form.save()
        login(self.request , user)
        messages.success(self.request , f"Welcome to TaskMaster, {user.username}! Your account has been created successfully!")
        return HttpResponseRedirect(self.get_success_url())
    
    # No "Please fix the issues below" message here: the sign-up page shows each error next to
    # its field and doesn't display messages, so it used to pop up later on the dashboard.

    def get_context_data(self , **kwargs) :
        context = super().get_context_data(**kwargs)
        context["title"] = "register"
        return context
    
    
    
    
class ResetPasswordView(PasswordResetView):
    """'Forgot password?': emails a one-time link (plain text plus a nicer HTML version)."""
    form_class = ResetPasswordForm
    template_name = "registrations/password_reset_form.html"
    email_template_name = "registrations/password_reset_email.txt"
    html_email_template_name = "registrations/password_reset_email.html"
    subject_template_name = "registrations/password_reset_subject.txt"
    success_url = reverse_lazy("Manager:password_reset_done")

    def form_valid(self, form):
        response = super().form_valid(form)
        if form.send_failed:
            # Don't pretend it worked: the person would wait for an email that never comes.
            form.add_error(None, "We couldn't send the email right now. Please try again in a few minutes.")
            return self.render_to_response(self.get_context_data(form=form))
        return response


class CustomLoginView(LoginView) :
    form_class = CustomLoginForm
    template_name = "registrations/login.html"
    redirect_authenticated_user = True
    
    def get_success_url(self) :
        return reverse_lazy("Manager:dashboard")
    
    def form_valid(self , form) :
        # The login field holds the email; greet the person by their name (or username) instead.
        user = form.get_user()
        name = user.first_name or user.username
        messages.success(self.request , f"Welcome back to TaskMaster, {name}!")
        return super().form_valid(form)
    
    # Errors are shown on the login page itself (form.non_field_errors in the template).
    
    
    
    
# The username change now lives on the profile page (profile_views.ProfileView).
    
    
    
    
    
