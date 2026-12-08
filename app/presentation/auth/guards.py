from functools import wraps

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404


def roles(*allowed):
    """Server-side role check. Hiding a link is not access control; this is."""

    def decorator(view):
        @login_required
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if request.user.role not in allowed:
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapped

    return decorator


student_only = roles("student")
teaching_only = roles("instructor", "advisor")
staff_only = roles("instructor", "advisor", "administrator")


def tools_only(view):
    """The evaluation tools: administrators only, and only while EVALUATION_TOOLS is on."""

    @login_required
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not settings.EVALUATION_TOOLS:
            raise Http404
        if request.user.role != "administrator":
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return wrapped
