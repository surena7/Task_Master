"""Achievement badges: a tier-shaped medal with the achievement's icon inside.

    {% load achievement_tags %}
    {% achievement_badge item.a unlocked=item.unlocked size="md" %}

Bronze = circle, Silver = shield, Gold = hexagon, Platinum = star, Diamond = diamond.
Styles live in static/Manager/css/achievements.css.
"""
import itertools

from django import template

register = template.Library()
_ids = itertools.count(1)

# Frame outlines in a 0 0 100 100 box.
SHAPES = {
    "bronze": "M50 6 A44 44 0 1 1 49.99 6 Z",
    "silver": "M50 5 L88 18 L88 50 C88 72 72 88 50 96 C28 88 12 72 12 50 L12 18 Z",
    "gold": "M50 4 L90 27 L90 73 L50 96 L10 73 L10 27 Z",
    "platinum": ("M50 3 L61 19 L80 13 L78 33 L96 42 L82 56 L90 75 L70 76 L63 95 L50 82 "
                 "L37 95 L30 76 L10 75 L18 56 L4 42 L22 33 L20 13 L39 19 Z"),
    "diamond": "M50 3 L95 50 L50 97 L5 50 Z",
}
# Inner ring (slightly smaller copy of the frame) gives the medal a raised rim.
INNER_SCALE = {"bronze": .78, "silver": .78, "gold": .78, "platinum": .66, "diamond": .7}


@register.inclusion_tag("Manager/_achievement_badge.html")
def achievement_badge(achievement, unlocked=True, size="md", animate=False):
    tier = achievement.tier
    return {
        "a": achievement,
        "tier": tier,
        "unlocked": unlocked,
        "size": size,
        "animate": animate,
        "shape": SHAPES[tier],
        "inner": INNER_SCALE[tier],
        "uid": f"ach{next(_ids)}",
    }
