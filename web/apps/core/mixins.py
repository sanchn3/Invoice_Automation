"""
Shared role constants, helpers, and access-control primitives.
Imported by views.py, middleware.py, and templatetags/role_tags.py.
"""

from functools import wraps

from django.http import HttpResponseForbidden
from django.shortcuts import redirect
from django.views import View

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

GROUP_NAMES = ["Admin", "Accounting", "Lead", "Viewer"]

ROLE_HOME = {
    "Admin": "/invoices/pipeline/",
    "Accounting": "/accounting/review/",
    "Lead": "/reports/",
    "Viewer": "/",
}

# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------


def get_role(user) -> str | None:
    """Return the first matching group name for the user, or None."""
    for g in GROUP_NAMES:
        if user.groups.filter(name=g).exists():
            return g
    return None


# ---------------------------------------------------------------------------
# Class-based view mixin
# ---------------------------------------------------------------------------


class RoleRequiredMixin(View):
    """
    CBV mixin — set `allowed_roles = [...]` on the subclass.
    Returns 403 if the authenticated user's role is not in allowed_roles.
    """

    allowed_roles: list[str] = []

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect(f"/login/?next={request.path}")
        if get_role(request.user) not in self.allowed_roles:
            return HttpResponseForbidden("403 Forbidden")
        return super().dispatch(request, *args, **kwargs)


# ---------------------------------------------------------------------------
# Function-based view decorator
# ---------------------------------------------------------------------------


def role_required(roles: list[str]):
    """
    Decorator for FBVs. Usage::

        @role_required(["Admin"])
        def my_view(request): ...
    """

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect(f"/login/?next={request.path}")
            if get_role(request.user) not in roles:
                return HttpResponseForbidden("403 Forbidden")
            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator
