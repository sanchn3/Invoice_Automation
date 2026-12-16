from django.contrib.auth import authenticate, login, logout
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from .mixins import ROLE_HOME, get_role, role_required


# ---------------------------------------------------------------------------
# Auth views (public — excluded from LoginRequiredMiddleware)
# ---------------------------------------------------------------------------


def login_view(request):
    if request.user.is_authenticated:
        return redirect("home")

    error = None
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            next_url = request.GET.get("next") or ROLE_HOME.get(get_role(user), "/")
            return redirect(next_url)
        error = "Invalid username or password."

    return render(request, "apps/core/login.html", {"error": error})


@require_POST
def logout_view(request):
    logout(request)
    return redirect("/login/")


# ---------------------------------------------------------------------------
# Home redirect — dispatches each role to its landing page
# ---------------------------------------------------------------------------


def home_redirect(request):
    role = get_role(request.user)
    if role is None:
        return redirect("/login/")
    if role == "Viewer":
        # Viewer's home IS this page — render directly to avoid redirect loop
        return render(request, "apps/core/home.html", {"role": role})
    return redirect(ROLE_HOME[role])


# ---------------------------------------------------------------------------
# Role-restricted placeholder home views
# ---------------------------------------------------------------------------


@role_required(["Admin"])
def admin_home(request):
    return render(request, "apps/core/home.html", {"role": "Admin"})


@role_required(["Accounting"])
def accounting_home(request):
    return render(request, "apps/core/home.html", {"role": "Accounting"})


@role_required(["Lead"])
def lead_home(request):
    return render(request, "apps/core/home.html", {"role": "Lead"})
