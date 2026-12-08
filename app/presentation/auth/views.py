from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from app.business import identity


def login_view(request):
    if request.method == "POST":
        user = authenticate(request, username=request.POST.get("username", "").strip(), password=request.POST.get("password", ""))
        if user is not None:
            login(request, user)
            return redirect("home")
        messages.error(request, "That username and password do not match an account.")
    accounts = identity.sample_accounts() if settings.EVALUATION_TOOLS else []
    return render(request, "auth/login.html", {"accounts": accounts})


@require_POST
def quick_login(request):
    """One-click sign-in as a sample account. Exists only while EVALUATION_TOOLS is on."""
    if not settings.EVALUATION_TOOLS:
        raise Http404
    account = identity.sample_accounts().filter(username=request.POST.get("username", "")).first()
    if account is None:
        raise Http404
    login(request, account, backend="django.contrib.auth.backends.ModelBackend")
    return redirect("home")


@require_POST
def logout_view(request):
    logout(request)
    return redirect("login")


@login_required
def home(request):
    if request.user.role == "student":
        return redirect("student_dashboard")
    if request.user.teaches:
        return redirect("instructor_dashboard")
    return redirect("administration")
