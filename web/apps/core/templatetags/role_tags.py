from django import template

from apps.core.mixins import get_role

register = template.Library()


@register.filter
def has_role(user, role: str) -> bool:
    """Template filter: {% if request.user|has_role:"Admin" %}"""
    return get_role(user) == role
