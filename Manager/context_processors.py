from django.conf import settings


def push(request):
    """Gives templates the Web Push public key (empty when push isn't set up)."""
    return {
        "VAPID_PUBLIC_KEY": settings.VAPID_PUBLIC_KEY,
        "PUSH_ENABLED": bool(settings.VAPID_PUBLIC_KEY and settings.VAPID_PRIVATE_KEY),
    }
