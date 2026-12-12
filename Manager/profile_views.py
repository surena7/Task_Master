"""The logged-in user's own profile: account info, stats and self-service editing."""
from django.contrib import messages
from django.contrib.auth import logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.db.models import Avg, Q
from django.shortcuts import redirect
from django.utils import timezone
from django.views.generic import TemplateView

from .forms import (
    DeleteAccountForm, EmailChangeForm, ProfileDetailsForm, ProfilePasswordForm, UsernameChangeForm,
)
from .achievements import ACHIEVEMENTS, achievement_overview, check_achievements
from .models import CustomUser, Goal, RecurringTasks, Task
from .reminder_check import email_reminders_available


def leaderboard_place(user):
    """(place, number of ranked users) using the same order as the leaderboard; place is None if inactive."""
    active = CustomUser.objects.filter(is_active=True)
    total = active.count()
    if not user.is_active:
        return None, total
    above = active.filter(
        Q(scores__gt=user.scores)
        | Q(scores=user.scores, date_joined__lt=user.date_joined)
        | Q(scores=user.scores, date_joined=user.date_joined, id__lt=user.id)
    ).count()
    return above + 1, total


class ProfileView(LoginRequiredMixin, TemplateView):
    template_name = "Manager/profile.html"

    FORMS = {
        "details": lambda user, data=None: ProfileDetailsForm(data, instance=user),
        "username": lambda user, data=None: UsernameChangeForm(user, data),
        "email": lambda user, data=None: EmailChangeForm(user, data),
        "password": lambda user, data=None: ProfilePasswordForm(user, data),
        "delete": lambda user, data=None: DeleteAccountForm(user, data),
    }

    def get_context_data(self, bound_forms=None, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        check_achievements(user)
        context["achievements"] = achievement_overview(user)
        forms = {name: make(user) for name, make in self.FORMS.items()}
        forms.update(bound_forms or {})  # a form that failed keeps its input and errors

        now = timezone.now()
        tasks = Task.objects.filter(user=user)
        goals = Goal.objects.filter(user=user)
        place, ranked = leaderboard_place(user)
        today = timezone.localdate()
        today_completed = user.TCTC if user.last_active_date == today else 0
        context.update({
            # Points are earned for the first 10 completed tasks each day (see CustomUser.task_score).
            "scoring_left": max(0, 10 - today_completed),
            "forms": forms,
            "open_section": next(iter(bound_forms), "") if bound_forms else self.request.GET.get("section", ""),
            "place": place,
            "ranked_users": ranked,
            "today_completed": today_completed,
            "task_count": tasks.count(),
            "done_count": tasks.filter(finished=True).count(),
            "pending_count": tasks.filter(finished=False).count(),
            "overdue_count": tasks.filter(finished=False, due_date__lt=now).count(),
            "goal_count": goals.count(),
            "goals_completed": goals.filter(status="completed").count(),
            "goal_progress": round(goals.aggregate(p=Avg("progress_percentage"))["p"] or 0),
            "recurring_count": RecurringTasks.objects.filter(user=user, is_active=True).count(),
            "recent_done": tasks.filter(finished=True).order_by("-completed_at", "-pk")[:5],
            "devices": user.push_subscriptions.all(),
            "email_reminders_available": email_reminders_available(),
            "time_zone": timezone.get_current_timezone_name(),
            "local_now": timezone.localtime(),
            "is_last_superuser": user.is_superuser and not CustomUser.objects.filter(
                is_superuser=True, is_active=True).exclude(pk=user.pk).exists(),
        })
        return context

    def post(self, request, *args, **kwargs):
        name = request.POST.get("form")
        if name == "reminder_email":
            on = request.POST.get("email_reminders") == "on"
            request.user.email_reminders = on
            request.user.save(update_fields=["email_reminders"])
            messages.success(request, "Reminder emails are on: when no device can show a reminder, it's emailed to you."
                             if on else "Reminder emails are off. Reminders only go to your devices.")
            return redirect(f"{request.path}?section=notifications")
        if name not in self.FORMS:
            return redirect("Manager:profile")
        user = request.user
        form = self.FORMS[name](user, request.POST)
        if not form.is_valid():
            messages.error(request, "Please fix the problem shown below.")
            return self.render_to_response(self.get_context_data(bound_forms={name: form}))

        if name == "details":
            form.save()
            messages.success(request, "Your name was saved.")
        elif name == "username":
            old = user.username
            user.change_username(form.cleaned_data["username"])
            messages.success(request, f"Your username changed from {old} to {user.username}.")
        elif name == "email":
            user.email = form.cleaned_data["email"]
            user.save(update_fields=["email"])
            messages.success(request, f"Your email is now {user.email}. Use it the next time you log in.")
        elif name == "password":
            form.save()
            update_session_auth_hash(request, form.user)  # stay logged in on this device
            messages.success(request, "Your password was changed. Other devices were logged out.")
        elif name == "delete":
            if user.is_superuser and not CustomUser.objects.filter(
                    is_superuser=True, is_active=True).exclude(pk=user.pk).exists():
                messages.error(request, "You are the last superuser. Make someone else a superuser before deleting your account.")
                return redirect("Manager:profile")
            logout(request)
            user.delete()
            return redirect("web:home")
        return redirect(f"{request.path}?section={name}")


# ---------- Public player profiles (reached from the leaderboard) ----------

TOP_LIST_SIZE = 10


def top_player_ids():
    """Ids of the players currently shown in the leaderboard's top 10."""
    return list(
        CustomUser.objects.filter(is_active=True)
        .order_by("-scores", "date_joined", "id")
        .values_list("pk", flat=True)[:TOP_LIST_SIZE]
    )


class PlayerProfileView(LoginRequiredMixin, TemplateView):
    """A read-only, public view of a top-10 player. Shows no email or task titles."""

    template_name = "Manager/player_profile.html"

    def get(self, request, pk, *args, **kwargs):
        if pk == request.user.pk:
            return redirect("Manager:profile")  # your own profile has more (and editable) details
        player = CustomUser.objects.filter(pk=pk, is_active=True).first()
        if player is None or (pk not in top_player_ids() and not request.user.is_superuser):
            # Only top-10 players have public profiles.
            return self.render_to_response({"not_available": True}, status=404)
        return self.render_to_response(self.get_context_data(player=player))

    @staticmethod
    def unlocked_badges(player):
        """The player's unlocked achievements, toughest first."""
        from .models import UserAchievement
        defs = [ua.definition for ua in UserAchievement.objects.filter(user=player) if ua.definition]
        return sorted(defs, key=lambda a: -a.tier_rank)

    def get_context_data(self, player=None, **kwargs):
        context = super().get_context_data(**kwargs)
        place, ranked = leaderboard_place(player)
        my_place, _ = leaderboard_place(self.request.user)
        goals = Goal.objects.filter(user=player)
        context.update({
            "player": player,
            "place": place,
            "ranked_users": ranked,
            "goals_completed": goals.filter(status="completed").count(),
            "goals_active": goals.filter(status__in=["pending", "in_progress"]).count(),
            "my_place": my_place,
            "points_gap": player.scores - self.request.user.scores,
            "points_gap_abs": abs(player.scores - self.request.user.scores),
            "player_achievements": self.unlocked_badges(player),
            "achievement_total": len(ACHIEVEMENTS),
        })
        return context


@login_required
@require_POST
def achievements_seen(request):
    """Called after the unlock animation has been shown."""
    from .models import UserAchievement
    count = UserAchievement.objects.filter(user=request.user, seen=False).update(seen=True)
    return JsonResponse({"ok": True, "seen": count})


@login_required
@require_POST
def tutorial_done(request):
    """The guided tour was finished (or skipped)."""
    user = request.user
    skipped = request.POST.get("skipped") == "1"
    user.tutorial_completed_at = timezone.now()
    user.tutorial_skipped = skipped
    user.save(update_fields=["tutorial_completed_at", "tutorial_skipped"])
    return JsonResponse({"ok": True, "skipped": skipped})
