from django.contrib import messages
from django.shortcuts import redirect
from django.views.decorators.http import require_POST

from app.business import waitlist
from app.presentation.auth.guards import student_only
from app.shared.errors import DomainError


@student_only
@require_POST
def join(request):
    try:
        waitlist.join(request.user.id, int(request.POST["slot"]))
        messages.success(request, "You are on the waitlist. If a seat opens you are booked automatically, in order.")
    except waitlist.SeatAvailable:
        messages.info(request, "A seat is open in that slot now, so you can book it directly.")
        return redirect("book")
    except DomainError as refusal:
        messages.error(request, f"{refusal.code} {refusal.name}: {refusal.message}")
    return redirect("student_dashboard")


@student_only
@require_POST
def leave(request, entry_id):
    waitlist.leave(entry_id, request.user.id)
    messages.success(request, "You left the waitlist.")
    return redirect("student_dashboard")
