"""Admin control panel: superusers manage users (ban, role, points, delete) and announcements.

Every change is written to AdminAction so there is a record of who did what.
"""
from datetime import timedelta
from functools import wraps

from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import SetPasswordForm
from django.contrib.sessions.models import Session
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.views.generic import ListView, TemplateView

from .admin_views import SuperuserRequiredMixin
from .forms import AnnouncementForm, BanForm, DeleteUserForm, RoleForm, ScoreForm
from .models import AdminAction, Announcement, CustomUser


def superuser_required(view):
    """Function-view version of SuperuserRequiredMixin."""
    @wraps(view)
    @login_required
    def wrapped(request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapped


def end_sessions(user):
    """Log a user out everywhere (used when banning)."""
    for session in Session.objects.filter(expire_date__gt=timezone.now()):
        if session.get_decoded().get("_auth_user_id") == str(user.pk):
            session.delete()


def is_last_superuser(user):
    return (
        user.is_superuser and user.is_active
        and not CustomUser.objects.filter(is_superuser=True, is_active=True).exclude(pk=user.pk).exists()
    )


def form_errors(form):
    return " ".join(str(e) for errors in form.errors.values() for e in errors)


# ---------- Pages ----------

class ControlPanelView(SuperuserRequiredMixin, TemplateView):
    template_name = "Manager/control_panel.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        users = CustomUser.objects.all()
        context.update({
            "total_users": users.count(),
            "active_users": users.filter(is_active=True).count(),
            "banned_count": users.filter(is_active=False).count(),
            "superuser_count": users.filter(is_superuser=True).count(),
            "staff_count": users.filter(is_staff=True, is_superuser=False).count(),
            "active_today": users.filter(last_active_date=timezone.localdate()).count(),
            "new_this_week": users.filter(date_joined__gte=timezone.now() - timedelta(days=7)).count(),
            "banned_users": users.filter(is_active=False).order_by("-banned_at", "email")[:10],
            "team": users.filter(is_staff=True).order_by("-is_superuser", "email"),
            "recent_actions": AdminAction.objects.select_related("admin", "target")[:12],
            "announcements": Announcement.objects.select_related("created_by")[:10],
            "announcement_form": AnnouncementForm(),
        })
        return context


class AdminLogView(SuperuserRequiredMixin, ListView):
    template_name = "Manager/admin_log.html"
    context_object_name = "actions"
    paginate_by = 30

    def get_queryset(self):
        qs = AdminAction.objects.select_related("admin", "target")
        action = self.request.GET.get("action", "")
        if action in dict(AdminAction.ACTIONS):
            qs = qs.filter(action=action)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["action_filter"] = self.request.GET.get("action", "")
        context["action_choices"] = AdminAction.ACTIONS
        return context


# ---------- User actions (POST only) ----------

USER_ACTIONS = {"ban", "unban", "role", "score", "username", "password", "delete"}


@superuser_required
@require_POST
def user_action(request, pk, action):
    if action not in USER_ACTIONS:
        raise Http404
    target = get_object_or_404(CustomUser, pk=pk)
    admin = request.user
    back = redirect("Manager:admin_user_detail", pk=target.pk)
    is_self = target.pk == admin.pk

    if action == "ban":
        if is_self:
            messages.error(request, "You can't ban your own account.")
            return back
        if is_last_superuser(target):
            messages.error(request, "This is the last superuser; make someone else a superuser first.")
            return back
        form = BanForm(request.POST)
        if not form.is_valid():
            messages.error(request, form_errors(form))
            return back
        reason = form.cleaned_data["reason"].strip()
        target.is_active = False
        target.banned_at = timezone.now()
        target.ban_reason = reason
        target.save(update_fields=["is_active", "banned_at", "ban_reason"])
        end_sessions(target)
        AdminAction.log(admin, AdminAction.BAN, target, reason or "No reason given")
        messages.success(request, f"{target.username} is banned and has been logged out.")

    elif action == "unban":
        target.is_active = True
        target.banned_at = None
        target.ban_reason = ""
        target.save(update_fields=["is_active", "banned_at", "ban_reason"])
        AdminAction.log(admin, AdminAction.UNBAN, target)
        messages.success(request, f"{target.username} can log in again.")

    elif action == "role":
        form = RoleForm(request.POST)
        if not form.is_valid():
            messages.error(request, form_errors(form))
            return back
        new_role = form.cleaned_data["role"]
        old_label = target.get_role_display()
        if new_role == target.role:
            messages.info(request, f"{target.username} is already a {old_label.lower()}.")
            return back
        if is_self:
            messages.error(request, "You can't change your own role. Ask another superuser.")
            return back
        if new_role != CustomUser.ROLE_SUPERUSER and is_last_superuser(target):
            messages.error(request, "This is the last superuser; make someone else a superuser first.")
            return back
        target.is_superuser = new_role == CustomUser.ROLE_SUPERUSER
        target.is_staff = new_role in (CustomUser.ROLE_STAFF, CustomUser.ROLE_SUPERUSER)
        target.save(update_fields=["is_superuser", "is_staff"])
        AdminAction.log(admin, AdminAction.ROLE, target, f"{old_label} → {target.get_role_display()}")
        messages.success(request, f"{target.username} is now a {target.get_role_display().lower()}.")

    elif action == "score":
        form = ScoreForm(request.POST)
        if not form.is_valid():
            messages.error(request, form_errors(form))
            return back
        op = form.cleaned_data["operation"]
        amount = form.cleaned_data["amount"] or 0
        reason = form.cleaned_data["reason"].strip()
        with transaction.atomic():
            target = CustomUser.objects.select_for_update().get(pk=target.pk)
            before = target.scores
            if op == "add":
                target.scores = before + amount
                log_action = AdminAction.SCORE_ADD
            elif op == "remove":
                target.scores = max(0, before - amount)
                log_action = AdminAction.SCORE_REMOVE
            else:
                target.scores = 0
                log_action = AdminAction.SCORE_RESET
            target.save(update_fields=["scores"])
        change = target.scores - before
        details = f"{before} → {target.scores} ({change:+d})" + (f" · {reason}" if reason else "")
        AdminAction.log(admin, log_action, target, details)
        messages.success(request, f"{target.username} now has {target.scores} points ({change:+d}).")

    elif action == "username":
        target.can_change_username = True
        target.save(update_fields=["can_change_username"])
        AdminAction.log(admin, AdminAction.USERNAME_RESET, target)
        messages.success(request, f"{target.username} can change their username again.")

    elif action == "password":
        # SetPasswordForm checks both fields match and runs the site's password rules.
        form = SetPasswordForm(target, request.POST)
        if not form.is_valid():
            messages.error(request, form_errors(form))
            return back
        form.save()
        if is_self:
            update_session_auth_hash(request, target)  # keep the admin logged in here
        else:
            # Django already rejects old sessions after a password change; this
            # also removes them from the database right away.
            end_sessions(target)
        # Never store the password itself in the log.
        AdminAction.log(admin, AdminAction.PASSWORD, target)
        messages.success(request, f"Password for {target.username} was changed."
                         + ("" if is_self else " They were logged out of all devices."))

    elif action == "delete":
        if is_self:
            messages.error(request, "You can't delete your own account here.")
            return back
        if is_last_superuser(target):
            messages.error(request, "This is the last superuser; make someone else a superuser first.")
            return back
        form = DeleteUserForm(request.POST, target=target)
        if not form.is_valid():
            messages.error(request, form_errors(form))
            return back
        label = f"{target.username} ({target.email})"
        AdminAction.log(admin, AdminAction.DELETE, target, f"Deleted {label} with {target.scores} points")
        end_sessions(target)
        target.delete()
        messages.success(request, f"The account {label} and all its tasks were deleted.")
        return redirect("Manager:admin_leaderboard")

    return back


# ---------- Announcements ----------

@superuser_required
@require_POST
def announcement_create(request):
    form = AnnouncementForm(request.POST)
    if form.is_valid():
        ann = form.save(commit=False)
        ann.created_by = request.user
        ann.save()
        AdminAction.log(request.user, AdminAction.ANNOUNCE, details=f"Posted: {ann.message}")
        messages.success(request, "Announcement posted. Everyone will see it on their dashboard.")
    else:
        messages.error(request, form_errors(form))
    return redirect("Manager:control_panel")


@superuser_required
@require_POST
def announcement_toggle(request, pk):
    ann = get_object_or_404(Announcement, pk=pk)
    ann.is_active = not ann.is_active
    ann.save(update_fields=["is_active"])
    state = "shown again" if ann.is_active else "hidden"
    AdminAction.log(request.user, AdminAction.ANNOUNCE, details=f"{state.capitalize()}: {ann.message}")
    messages.success(request, f"Announcement {state}.")
    return redirect("Manager:control_panel")


@superuser_required
@require_POST
def announcement_delete(request, pk):
    ann = get_object_or_404(Announcement, pk=pk)
    AdminAction.log(request.user, AdminAction.ANNOUNCE, details=f"Deleted: {ann.message}")
    ann.delete()
    messages.success(request, "Announcement deleted.")
    return redirect("Manager:control_panel")
