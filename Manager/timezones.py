"""Each user's own time zone.

The browser reports its time zone (e.g. "Asia/Tehran") in the ``tm_tz`` cookie
(set by static/Manager/js/timezone.js on every page). The middleware below makes
it the active time zone for the request, so:

* a date & time the user types (e.g. 9:01 PM) means 9:01 PM on *their* clock,
* times are shown on their clock,
* "today", "tomorrow" and streak days follow their calendar.

The zone is also saved on the user, so reminders sent in the background (with no
request) are worded in the user's time too.
"""
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings
from django.utils import timezone

COOKIE = "tm_tz"


def valid_zone(name):
    """The ZoneInfo for a time zone name, or None if it isn't a real zone."""
    if not name or len(name) > 64 or "\\" in name or ".." in name:
        return None
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return None


def zone_or_default(name):
    return valid_zone(name) or ZoneInfo(settings.TIME_ZONE)


class UserTimezoneMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        from urllib.parse import unquote
        name = unquote(request.COOKIES.get(COOKIE, ""))   # browsers may send "Asia%2FTehran"
        zone = valid_zone(name)
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            if zone and user.timezone != name:
                # Remember it for reminders sent in the background.
                from django.contrib.auth import get_user_model
                get_user_model().objects.filter(pk=user.pk).update(timezone=name)
                user.timezone = name
            elif not zone:
                zone = valid_zone(user.timezone)   # e.g. first visit on a new device
        if zone:
            timezone.activate(zone)
        else:
            timezone.deactivate()
        try:
            return self.get_response(request)
        finally:
            timezone.deactivate()
