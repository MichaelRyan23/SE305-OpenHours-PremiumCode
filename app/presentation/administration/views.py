from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from app.business.administration import sample_data
from app.business.booking import race_check
from app.business.synchronization import proposals
from app.business import notification_contracts
from app.presentation.auth.guards import roles, tools_only
from app.worker import notifications


@roles("administrator")
def administration(request):
    return render(request, "administration/home.html", {"outbox": notification_contracts.outbox(30)})


@tools_only
def tools(request):
    result = None
    if request.method == "POST":
        count = max(2, min(50, int(request.POST.get("count", 20) or 20)))
        capacity = max(1, min(10, int(request.POST.get("capacity", 1) or 1)))
        runner = race_check.run_naive if request.POST.get("mode") == "naive" else race_check.run_safe
        result = runner(count, capacity)
    return render(request, "administration/tools.html", {"result": result})


@tools_only
@require_POST
def expire_offers(request):
    count = proposals.expire_due(force=True)
    messages.success(request, f"Fast-forwarded past the deadline: {count} unanswered offer(s) expired.")
    return redirect("tools")


@tools_only
@require_POST
def deliver_notifications(request):
    messages.success(request, f"Worker pass complete: {notifications.drain_once(100)} notification(s) delivered.")
    return redirect("tools")


@tools_only
@require_POST
def reload_sample_data(request):
    sample_data.reset()
    return redirect("login")
