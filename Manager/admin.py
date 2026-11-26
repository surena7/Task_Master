from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.utils.html import format_html

from .achievements import BY_CODE
from .models import (
    AdminAction, Announcement, CustomUser, Goal, PushSubscription, RecurringTasks, Tag, Task, UserAchievement,
)

# ——— Branding (the look itself is in templates/admin/ + static/Manager/css/admin-theme.css) ———
admin.site.site_header = "TaskMaster Administration"
admin.site.site_title = "TaskMaster Admin"
admin.site.index_title = "Data & settings"
admin.site.site_url = "/dashboard/"   # "View site" opens the dashboard


def pill(text, color):
    """A small coloured label for list columns."""
    return format_html(
        '<span style="display:inline-block;padding:2px 9px;border-radius:999px;font-size:.72rem;font-weight:700;'
        'background:{}22;color:{};border:1px solid {}55;">{}</span>', color, color, color, text,
    )


# ——— Users ———
@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    list_display = ["email", "username", "role_badge", "scores", "streak_days", "total_completed_tasks", "status_badge", "date_joined"]
    list_filter = ["is_superuser", "is_staff", "is_active", "date_joined"]
    search_fields = ["email", "username", "first_name", "last_name"]
    ordering = ["-scores", "email"]
    list_per_page = 30

    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Personal info", {"fields": ("username", "first_name", "last_name")}),
        ("Points & streak", {"fields": ("scores", "total_completed_tasks", "current_streak", "longest_streak", "last_streak_date")}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Ban", {"fields": ("banned_at", "ban_reason"), "classes": ("collapse",)}),
        ("Important dates", {"fields": ("last_login", "date_joined", "last_active_date")}),
        ("Username change", {"fields": ("can_change_username", "username_changed_at"), "classes": ("collapse",)}),
        ("New-user tour", {"fields": ("tutorial_completed_at", "tutorial_skipped"), "classes": ("collapse",)}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("email", "password1", "password2")}),
    )

    @admin.display(description="Role", ordering="is_superuser")
    def role_badge(self, obj):
        if obj.is_superuser:
            return pill("Superuser", "#f59e0b")
        if obj.is_staff:
            return pill("Staff", "#a78bfa")
        return pill("Member", "#8b97c2")

    @admin.display(description="Status", ordering="is_active")
    def status_badge(self, obj):
        if obj.is_active:
            return pill("Active", "#10b981")
        return pill("Banned" if obj.banned_at else "Inactive", "#ef4444")

    @admin.display(description="Streak 🔥", ordering="current_streak")
    def streak_days(self, obj):
        return obj.streak


# ——— Tasks & organisation ———
@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ["title", "user", "priority", "due_date", "done_badge", "reminder_at", "recurring_series"]
    list_filter = ["finished", "priority", "reminder_enabled", ("recurring_series", admin.EmptyFieldListFilter)]
    search_fields = ["title", "description", "user__email", "user__username"]
    date_hierarchy = "due_date"
    autocomplete_fields = ["user"]
    raw_id_fields = ["parent_task", "recurring_series"]
    readonly_fields = ["reminder_at", "created_at", "updated_at", "completed_at"]
    list_select_related = ["user", "recurring_series"]
    fieldsets = (
        (None, {"fields": ("user", "title", "description", "priority", "tags")}),
        ("Dates", {"fields": ("due_date", "start_date", "finished", "completed_at")}),
        ("Reminder", {"fields": ("reminder_enabled", "reminder_type", "reminder_offset_minutes", "reminder_date", "reminder_at", "reminder_sent")}),
        ("More", {"fields": ("estimated_minutes", "spent_minutes", "parent_task", "recurring_series", "created_at", "updated_at"), "classes": ("collapse",)}),
    )

    @admin.display(description="Done", ordering="finished")
    def done_badge(self, obj):
        return pill("Done", "#10b981") if obj.finished else pill("Open", "#8b97c2")


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    list_display = ["name", "swatch", "user"]
    search_fields = ["name", "user__email"]
    list_select_related = ["user"]

    @admin.display(description="Colour")
    def swatch(self, obj):
        return format_html('<span style="display:inline-block;width:18px;height:18px;border-radius:50%;background:{};'
                           'border:1px solid rgba(255,255,255,.2);vertical-align:middle;"></span> {}', obj.color, obj.color)


@admin.register(Goal)
class GoalAdmin(admin.ModelAdmin):
    list_display = ["title", "user", "status", "priority", "progress_bar", "due_date"]
    list_filter = ["status", "priority"]
    search_fields = ["title", "description", "user__email"]
    list_select_related = ["user"]

    @admin.display(description="Progress", ordering="progress_percentage")
    def progress_bar(self, obj):
        return format_html(
            '<div style="width:110px;height:7px;border-radius:7px;background:rgba(127,127,127,.25);overflow:hidden;display:inline-block;'
            'vertical-align:middle;"><div style="width:{}%;height:100%;background:linear-gradient(90deg,#7c6df0,#6ee7b7);"></div></div> {}%',
            obj.progress_percentage, obj.progress_percentage,
        )


@admin.register(RecurringTasks)
class RecurringTasksAdmin(admin.ModelAdmin):
    list_display = ["title", "user", "repeat_cycle", "custom_repeat_cycle", "next_occurrence", "is_active"]
    list_filter = ["repeat_cycle", "is_active"]
    search_fields = ["title", "user__email"]
    list_select_related = ["user"]


# ——— Engagement ———
@admin.register(UserAchievement)
class UserAchievementAdmin(admin.ModelAdmin):
    list_display = ["achievement", "tier", "user", "unlocked_at", "seen"]
    list_filter = ["code", "seen"]
    search_fields = ["user__email", "user__username", "code"]
    list_select_related = ["user"]

    TIER_COLORS = {"bronze": "#c27a3a", "silver": "#9ca3af", "gold": "#f59e0b", "platinum": "#06b6d4", "diamond": "#a855f7"}

    @admin.display(description="Achievement", ordering="code")
    def achievement(self, obj):
        a = BY_CODE.get(obj.code)
        return a.name if a else obj.code

    @admin.display(description="Tier")
    def tier(self, obj):
        a = BY_CODE.get(obj.code)
        return pill(a.tier_name, self.TIER_COLORS[a.tier]) if a else "—"


@admin.register(PushSubscription)
class PushSubscriptionAdmin(admin.ModelAdmin):
    list_display = ["device_name", "user", "created_at", "last_success_at"]
    search_fields = ["user__email", "user_agent"]
    list_select_related = ["user"]
    readonly_fields = ["endpoint", "p256dh", "auth", "user_agent", "created_at", "last_success_at"]


# ——— Control panel records ———
@admin.register(AdminAction)
class AdminActionAdmin(admin.ModelAdmin):
    """The control panel's activity log. Read-only so the history can't be rewritten."""
    list_display = ["created_at", "admin_label", "action", "target_label", "details"]
    list_filter = ["action"]
    search_fields = ["admin_label", "target_label", "details"]
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    list_display = ["message", "level", "is_active", "created_by", "created_at"]
    list_filter = ["level", "is_active"]
