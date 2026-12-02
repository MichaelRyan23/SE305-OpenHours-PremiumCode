from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from app.business.administration import demo_data
from app.business.booking import race_demo
from app.business.synchronization import proposals
from app.business import notification_contracts
from app.presentation.auth.guards import demo_only, roles
from app.worker import notifications


@roles("administrator")
def administration(request):
    return render(request, "administration/home.html", {"outbox": notification_contracts.outbox(30)})


@demo_only
def demo_tools(request):
    result = None
    if request.method == "POST":
        count = max(2, min(50, int(request.POST.get("count", 20) or 20)))
        capacity = max(1, min(10, int(request.POST.get("capacity", 1) or 1)))
        runner = race_demo.run_naive if request.POST.get("mode") == "naive" else race_demo.run_safe
        result = runner(count, capacity)
    return render(request, "administration/demo_tools.html", {"result": result})


@demo_only
@require_POST
def demo_expire_offers(request):
    count = proposals.expire_due(force=True)
    messages.success(request, f"Fast-forwarded past the deadline: {count} unanswered offer(s) expired.")
    return redirect("demo_tools")


@demo_only
@require_POST
def demo_deliver_mail(request):
    messages.success(request, f"Worker pass complete: {notifications.drain_once(100)} notification(s) delivered.")
    return redirect("demo_tools")


@demo_only
@require_POST
def demo_reset(request):
    demo_data.reset()
    return redirect("login")
