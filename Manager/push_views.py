"""Endpoints for turning device notifications on/off, plus the service worker and app manifest."""
import json

from django.contrib.auth.decorators import login_required
from django.http import HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.templatetags.static import static
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST
from django.contrib import messages

from .models import PushSubscription
from .push import push_configured, send_to_subscription


def _json_body(request):
    try:
        return json.loads(request.body or b"{}")
    except (ValueError, UnicodeDecodeError):
        return None


@login_required
@require_POST
def subscribe(request):
    """Save the browser's push subscription for the logged-in user."""
    if not push_configured():
        return JsonResponse({"ok": False, "error": "Notifications are not set up on this server yet."}, status=503)
    data = _json_body(request)
    keys = (data or {}).get("keys") or {}
    endpoint = (data or {}).get("endpoint", "")
    if not endpoint.startswith("https://") or not keys.get("p256dh") or not keys.get("auth"):
        return HttpResponseBadRequest("Invalid subscription")
    sub, created = PushSubscription.objects.update_or_create(
        endpoint=endpoint,
        defaults={
            "user": request.user,  # a shared browser moves to whoever turned it on last
            "p256dh": keys["p256dh"],
            "auth": keys["auth"],
            "user_agent": request.META.get("HTTP_USER_AGENT", "")[:400],
        },
    )
    from .achievements import check_achievements
    check_achievements(request.user)  # "Always in the Loop"
    return JsonResponse({"ok": True, "created": created, "device": sub.device_name, "id": sub.pk})


@login_required
@require_POST
def unsubscribe(request):
    data = _json_body(request) or {}
    deleted, _ = PushSubscription.objects.filter(user=request.user, endpoint=data.get("endpoint", "")).delete()
    return JsonResponse({"ok": True, "removed": bool(deleted)})


@login_required
@require_POST
def send_test(request):
    """Send a test notification to every device of the user."""
    subs = list(request.user.push_subscriptions.all())
    payload = {
        "title": "🔔 TaskMaster notifications work!",
        "body": "You'll get your task reminders here.",
        "url": "/dashboard/profile/?section=notifications",
        "tag": "taskmaster-test",
    }
    delivered = sum(send_to_subscription(s, payload) for s in subs)
    return JsonResponse({"ok": True, "devices": len(subs), "delivered": delivered})


@login_required
@require_POST
def remove_device(request, pk):
    sub = get_object_or_404(PushSubscription, pk=pk, user=request.user)
    name = sub.device_name
    sub.delete()
    messages.success(request, f"{name} will no longer receive reminders.")
    return redirect("/dashboard/profile/?section=notifications")


@never_cache
def service_worker(request):
    response = render(request, "sw.js", {
        "icon_url": static("Manager/img/icon-192.png"),
        "badge_url": static("Manager/img/badge-72.png"),
    }, content_type="application/javascript")
    response["Service-Worker-Allowed"] = "/"
    return response


def manifest(request):
    """Web app manifest so the site can be installed (needed for iPhone notifications)."""
    data = {
        "name": "TaskMaster",
        "short_name": "TaskMaster",
        "description": "Manage your daily tasks and long-term goals.",
        "start_url": "/dashboard/",
        "scope": "/",
        "display": "standalone",
        "background_color": "#0b0e1a",
        "theme_color": "#0b0e1a",
        "icons": [
            {"src": static("Manager/img/icon-192.png"), "sizes": "192x192", "type": "image/png"},
            {"src": static("Manager/img/icon-512.png"), "sizes": "512x512", "type": "image/png"},
            {"src": static("Manager/img/icon-maskable-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
    }
    return JsonResponse(data, content_type="application/manifest+json")
