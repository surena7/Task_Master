"""Send Web Push notifications to a user's devices (phones and computers)."""
import json
import logging

from django.conf import settings
from django.utils import timezone
from pywebpush import WebPushException, webpush

from .models import PushSubscription

logger = logging.getLogger(__name__)

# Push services answer 404/410 when a subscription is gone for good.
GONE_STATUSES = {404, 410}


def push_configured():
    return bool(settings.VAPID_PUBLIC_KEY and settings.VAPID_PRIVATE_KEY)


def send_to_subscription(sub, payload, ttl=24 * 3600):
    """Send one notification. Returns True if the push service accepted it."""
    try:
        webpush(
            subscription_info=sub.as_subscription_info(),
            data=json.dumps(payload),
            vapid_private_key=settings.VAPID_PRIVATE_KEY,
            vapid_claims={"sub": f"mailto:{settings.VAPID_ADMIN_EMAIL}"},
            ttl=ttl,
            timeout=10,
        )
    except WebPushException as exc:
        status = getattr(exc.response, "status_code", None)
        if status in GONE_STATUSES:
            logger.info("Removing expired push subscription %s (%s)", sub.pk, status)
            sub.delete()
        else:
            logger.warning("Push to subscription %s failed: %s", sub.pk, exc)
        return False
    except Exception as exc:  # network problems etc. should never break the caller
        logger.warning("Push to subscription %s failed: %s", sub.pk, exc)
        return False
    PushSubscription.objects.filter(pk=sub.pk).update(last_success_at=timezone.now())
    return True


def send_to_user(user, title, body, url="/dashboard/", tag=None):
    """Notify all of a user's devices. Returns how many devices accepted it."""
    if not push_configured():
        return 0
    payload = {"title": title, "body": body, "url": url, "tag": tag or "taskmaster"}
    return sum(send_to_subscription(sub, payload) for sub in list(user.push_subscriptions.all()))
