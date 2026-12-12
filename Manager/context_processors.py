from django.conf import settings


def push(request):
    """Gives templates the Web Push public key (empty when push isn't set up)."""
    return {
        "VAPID_PUBLIC_KEY": settings.VAPID_PUBLIC_KEY,
        "PUSH_ENABLED": bool(settings.VAPID_PUBLIC_KEY and settings.VAPID_PRIVATE_KEY),
    }


def achievements(request):
    """Unlocked achievements whose animation hasn't been shown yet (evaluated only if a template asks)."""
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {}

    def unseen():
        from .models import UserAchievement
        rows = UserAchievement.objects.filter(user=user, seen=False).order_by("unlocked_at")[:30]
        return [ua for ua in rows if ua.definition]

    return {"unseen_achievements": unseen}


# url name -> tour page key (see static/Manager/js/tour.js)
TOUR_PAGES = {"dashboard": "dashboard", "goallist": "goals", "leader-board": "leaderboard", "profile": "profile"}


def tutorial(request):
    """Settings for the guided tour shown to new users."""
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {}
    from django.urls import reverse

    match = getattr(request, "resolver_match", None)
    page = TOUR_PAGES.get(match.url_name if match else "", "other")
    return {
        "tour_config": {
            "page": page,
            "autostart": user.tutorial_completed_at is None,
            "username": user.username or "",
            "doneUrl": reverse("Manager:tutorial_done"),
            "urls": {
                "dashboard": reverse("Manager:dashboard"),
                "goals": reverse("Manager:goallist"),
                "leaderboard": reverse("Manager:leader-board"),
                "profile": reverse("Manager:profile"),
                "newTask": reverse("Manager:dashboard") + "?show_form=1",
            },
        }
    }

