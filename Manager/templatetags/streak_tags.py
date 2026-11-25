"""The daily-streak flame.

Usage in a template:
    {% load streak_tags %}
    {% streak_flame user.streak size="md" at_risk=user.streak_at_risk show_number=True %}

The flame changes shape and colour as the streak grows (see STAGES).
Styles and animations live in static/Manager/css/streak.css.
"""
from django import template

register = template.Library()

# (minimum days, stage number, stage name)
STAGES = [
    (100, 6, "Legendary"),
    (30, 5, "Inferno"),
    (14, 4, "Blue-hot"),
    (7, 3, "Blaze"),
    (3, 2, "Flame"),
    (1, 1, "Spark"),
    (0, 0, "No streak"),
]

# Outer flame outline for each stage: it gets more tongues as the streak grows.
OUTER_SMALL = ("M32 10 C40 24 52 36 52 52 C52 66 43 76 32 76 "
               "C21 76 12 66 12 52 C12 36 24 24 32 10 Z")
OUTER_TWO = ("M30 4 C34 18 46 24 50 38 C52 30 50 24 48 20 C58 30 58 44 56 54 "
             "C54 68 44 76 32 76 C19 76 9 66 9 53 C9 38 22 30 24 18 "
             "C28 24 30 30 30 34 C34 26 33 14 30 4 Z")
OUTER_WILD = ("M32 2 C36 14 42 18 44 28 C48 22 48 16 46 10 C56 20 60 34 58 48 "
              "C62 44 62 38 61 34 C64 44 62 60 54 68 C48 74 40 77 32 77 "
              "C22 77 12 72 7 62 C2 52 4 40 9 32 C9 38 11 42 14 45 "
              "C12 32 18 22 26 16 C26 22 28 26 30 28 C33 20 34 10 32 2 Z")
INNER = "M32 34 C36 44 44 48 44 58 C44 67 39 72 32 72 C25 72 20 67 20 58 C20 50 28 44 32 34 Z"
CORE = "M32 52 C35 58 38 60 38 65 C38 69 35 71 32 71 C29 71 26 69 26 65 C26 60 29 58 32 52 Z"

OUTER_BY_STAGE = {0: OUTER_SMALL, 1: OUTER_SMALL, 2: OUTER_TWO, 3: OUTER_WILD, 4: OUTER_WILD, 5: OUTER_WILD, 6: OUTER_WILD}


def _stage(days):
    days = days or 0
    for minimum, number, name in STAGES:
        if days >= minimum:
            return number, name
    return 0, "No streak"


@register.filter
def flame_stage(days):
    return _stage(days)[0]


@register.filter
def flame_stage_name(days):
    return _stage(days)[1]


@register.simple_tag
def streak_next_stage(days):
    """Text like '2 more days to Blaze', or '' at the top stage."""
    days = days or 0
    upcoming = [(minimum, name) for minimum, _, name in STAGES if minimum > days]
    if not upcoming:
        return ""
    minimum, name = upcoming[-1]  # the closest stage above
    left = minimum - days
    return f"{left} more day{'s' if left != 1 else ''} to {name}"


@register.inclusion_tag("Manager/_streak_flame.html")
def streak_flame(days, size="md", at_risk=False, show_number=False):
    days = days or 0
    stage, name = _stage(days)
    if days:
        title = f"{days}-day streak · {name}"
        if at_risk:
            title += " · complete a task today to keep it!"
    else:
        title = "No streak yet · complete a task to light the flame"
    return {
        "days": days,
        "stage": stage,
        "size": size,
        "at_risk": bool(at_risk) and days > 0,
        "show_number": show_number,
        "title": title,
        "outer": OUTER_BY_STAGE[stage],
        "inner": INNER,
        "core": CORE,
    }
