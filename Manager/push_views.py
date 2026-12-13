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
        data = json.loads(request.body or b"{}")
    except (ValueError, UnicodeDecodeError):
        return None
    return data if isinstance(data, dict) else None   # e.g. a list would crash .get() below


@login_required
@require_POST
def subscribe(request):
    """Save the browser's push subscription for the logged-in user."""
    if not push_configured():
        return JsonResponse({"ok": False, "error": "Notifications are not set up on this server yet."}, status=503)
    data = _json_body(request)
    keys = (data or {}).get("keys")
    keys = keys if isinstance(keys, dict) else {}
    endpoint = str((data or {}).get("endpoint") or "")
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
    deleted, _ = PushSubscription.objects.filter(user=request.user, endpoint=str(data.get("endpoint") or "")).delete()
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
def send_test_email(request):
    """Send a test reminder email (the backup way reminders reach you)."""
    from django.conf import settings
    from django.core.mail import EmailMultiAlternatives
    from Manager.reminder_check import email_reminders_available
    if not email_reminders_available():
        return JsonResponse({"ok": False, "error": "Email isn't set up on this server yet."}, status=503)
    user = request.user
    message = EmailMultiAlternatives(
        subject="⏰ TaskMaster reminder emails work!",
        body=(f"Hi {user.username},\n\nThis is a test. When none of your devices can show a reminder, "
              "it will arrive in this inbox like this one.\n\n— TaskMaster"),
        from_email=settings.DEFAULT_FROM_EMAIL, to=[user.email])
    message.attach_alternative(
        "<div style='font-family:Arial,sans-serif;background:#0b0e1a;padding:24px 12px'>"
        "<div style='max-width:460px;margin:0 auto;background:#151a2e;border:1px solid #2a3150;border-radius:16px;"
        "padding:22px 24px;color:#e8ecff'><div style='font-size:13px;color:#a78bfa;font-weight:bold'>⏰ TASKMASTER</div>"
        "<h1 style='font-size:19px;color:#fff;margin:10px 0 8px'>Reminder emails work! ✅</h1>"
        "<p style='color:#c3cbe8;font-size:15px;line-height:1.6;margin:0'>When none of your devices can show a "
        "reminder, it will arrive in this inbox like this one.</p></div></div>", "text/html")
    try:
        message.send()
    except Exception:
        import logging
        logging.getLogger("Manager.email").exception("Test reminder email failed")
        return JsonResponse({"ok": False, "error": "The email couldn't be sent. Please try again later."}, status=502)
    return JsonResponse({"ok": True, "to": user.email})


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
