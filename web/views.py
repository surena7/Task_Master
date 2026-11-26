from django.shortcuts import redirect, render

from Manager.achievements import BY_CODE


def home(request):
    # Logged-in users skip the introduction page and go straight to their dashboard.
    if request.user.is_authenticated:
        return redirect("Manager:dashboard")
    return render(request, "web/home.html", {
        # Real achievement badges, one per tier, for the "Stay motivated" showcase.
        "showcase_badges": [BY_CODE[c] for c in ("first_task", "streak_7", "top_10", "rank_1", "tasks_1000")],
        # Streak lengths that show each flame stage.
        "showcase_flames": [1, 3, 7, 14, 30, 100],
    })
