from django.shortcuts import redirect


class LoginRequiredMiddleware:
    """
    Redirect unauthenticated users to /login/?next=<path>.
    Does NOT enforce roles — that is RoleRequiredMixin / @role_required.
    """

    EXEMPT_PREFIXES = ("/login/", "/logout/", "/admin/", "/static/")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.user.is_authenticated:
            path = request.path
            if not any(path.startswith(p) for p in self.EXEMPT_PREFIXES):
                return redirect(f"/login/?next={path}")
        return self.get_response(request)
