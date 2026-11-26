"""Numbers for the TaskMaster welcome panel on the Django admin start page."""
from datetime import timedelta

from django import template
from django.utils import timezone

register = template.Library()


@register.inclusion_tag("admin/_taskmaster_welcome.html", takes_context=True)
def taskmaster_welcome(context):
    from Manager.models import CustomUser, Goal, Task

    now = timezone.now()
    users = CustomUser.objects.all()
    return {
        "user": context.get("user"),
        "stats": [
            ("users", "Users", users.count()),
            ("user-check", "Active today", users.filter(last_active_date=timezone.localdate()).count()),
            ("user-plus", "New this week", users.filter(date_joined__gte=now - timedelta(days=7)).count()),
            ("list-check", "Open tasks", Task.objects.filter(finished=False).count()),
            ("check-double", "Done today", Task.objects.filter(finished=True, completed_at__date=timezone.localdate()).count()),
            ("bullseye", "Goals", Goal.objects.count()),
        ],
    }
