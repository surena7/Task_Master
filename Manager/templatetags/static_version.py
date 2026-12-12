"""{% static_v 'path' %}: like {% static %}, plus "?v=<last change time>".

Browsers keep CSS/JS files in their cache. Without a version in the URL they
can keep showing an old stylesheet after it changed (pages then look broken).
The version changes whenever the file changes, so browsers fetch the new one.

    {% load static_version %}
    <link rel="stylesheet" href="{% static_v 'web/css/base.css' %}">
"""
import os

from django import template
from django.contrib.staticfiles import finders
from django.templatetags.static import static

register = template.Library()

_paths = {}  # static path -> file on disk (looked up once)


@register.simple_tag
def static_v(path):
    url = static(path)
    if path not in _paths:
        _paths[path] = finders.find(path)
    found = _paths[path]
    if not found:
        return url
    try:
        version = int(os.path.getmtime(found))
    except OSError:
        return url
    return f"{url}{'&' if '?' in url else '?'}v={version}"


# ——— Icons (Font Awesome) ———
# The icon CDN (cdnjs, part of Cloudflare) is blocked or very slow on many connections,
# which leaves every icon blank. When the icons are installed inside the project
# (python manage.py install_icons, or get_icons.bat), TaskMaster serves its own copy.
ICONS_LOCAL = "vendor/fontawesome/css/all.min.css"
ICONS_CDN = "https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0-beta3/css/all.min.css"


@register.simple_tag
def icons_css():
    """<link> for the icon stylesheet: the project's own copy if installed, otherwise the CDN."""
    from django.utils.html import format_html
    if finders.find(ICONS_LOCAL):
        return format_html('<link rel="stylesheet" href="{}" />', static_v(ICONS_LOCAL))
    # Not installed: load from the CDN without holding up the page if it's slow or blocked.
    return format_html('<link rel="stylesheet" href="{}" media="print" onload="this.media=\'all\'" />', ICONS_CDN)
