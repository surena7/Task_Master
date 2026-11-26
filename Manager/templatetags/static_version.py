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
