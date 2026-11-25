from django.shortcuts import redirect, render


def home(request):
    # Logged-in users skip the introduction page and go straight to their dashboard.
    if request.user.is_authenticated:
        return redirect("Manager:dashboard")
    return render(request, "web/home.html")
