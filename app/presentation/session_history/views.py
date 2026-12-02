from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from app.business import identity, session_context
from app.business.booking import service as booking
from app.presentation.auth.guards import staff_only, teaching_only
from app.shared.time import now


def _with_actors(events):
    events = list(events)
    people = identity.users_by_ids(e.actor_id for e in events if e.actor_id)
    for event in events:
        actor = people.get(event.actor_id)
        event.actor_name = actor.display_name if actor else "system"
        event.details = ", ".join(f"{k}: {v}" for k, v in event.payload.items())
    return events


@teaching_only
def appointments(request):
    return render(request, "instructor/appointments.html", {
        "appointments": booking.all_for_instructor(request.user.id), "now": now()})


@teaching_only
@require_POST
def add_note(request, appointment_id):
    body = request.POST.get("body", "").strip()
    if body:
        try:
            session_context.add_note(appointment_id, request.user.id, body, shared=request.POST.get("shared") == "1")
        except PermissionError:
            raise Http404
        messages.success(request, "Note saved.")
    return redirect("instructor_appointments")


@teaching_only
@require_POST
def no_show(request, appointment_id):
    try:
        session_context.mark_no_show(appointment_id, request.user.id)
    except PermissionError:
        raise Http404
    messages.success(request, "Recorded as a no-show. The system applies no penalty; any response is up to you.")
    return redirect("instructor_appointments")


@teaching_only
@require_POST
def cancel(request, appointment_id):
    appointment = booking.get_appointment(appointment_id)
    if appointment.instructor_id != request.user.id:
        raise Http404
    booking.cancel(appointment_id, request.user.id, "Cancelled by the instructor.")
    messages.success(request, "Appointment cancelled. The student is notified.")
    return redirect("instructor_dashboard")


@staff_only
def history(request, appointment_id):
    appointment = booking.get_appointment(appointment_id)
    if request.user.teaches and appointment.instructor_id != request.user.id:
        raise Http404
    return render(request, "history.html", {
        "appointment": appointment, "events": _with_actors(session_context.history_of(appointment_id))})


@staff_only
def event_log(request):
    if request.user.teaches:
        events = session_context.recent_events_for_instructor(request.user.id)
    else:
        events = session_context.recent_events()
    return render(request, "event_log.html", {"events": _with_actors(events)})
