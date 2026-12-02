from datetime import date, timezone

from django.contrib import messages
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import dateformat
from django.views.decorators.http import require_POST

from app.business import availability, identity, notification_contracts, session_context, waitlist
from app.business.booking import service as booking
from app.business.synchronization import proposals
from app.presentation.auth.guards import student_only
from app.shared.errors import DomainError
from app.shared.time import local, now


@student_only
def dashboard(request):
    student = request.user
    current = now()
    history = list(booking.history_for_student(student.id, current))
    return render(request, "student/dashboard.html", {
        "upcoming": booking.upcoming_for_student(student.id, current),
        "offers": proposals.pending_for_student(student.id),
        "waiting": waitlist.for_student(student.id, current),
        "history": history,
        "shared_notes": session_context.shared_notes([a.id for a in history]),
        "inbox": notification_contracts.inbox_for(student.id, 6),
        "feed_url": request.build_absolute_uri(reverse("calendar_feed", args=[student.calendar_token])),
    })


@student_only
def book(request):
    student = request.user
    sections = list(identity.sections_for_student(student.id))
    if not sections:
        return render(request, "student/book.html", {"sections": []})

    chosen_id = request.POST.get("section") or request.GET.get("section")
    section = next((s for s in sections if str(s.id) == str(chosen_id)), sections[0])  # only enrolled sections are reachable
    days = availability.bookable_days(section)
    chosen_day = request.POST.get("date") or request.GET.get("date")
    try:
        day = date.fromisoformat(chosen_day) if chosen_day else None
    except ValueError:
        day = None
    if day not in days:
        day = days[0] if days else None

    context = {"sections": sections, "section": section, "days": days, "day": day, "topic": "", "selected_slot": None}

    if request.method == "POST":
        slot_id, topic = request.POST.get("slot"), request.POST.get("topic", "")
        context.update(topic=topic, selected_slot=slot_id)
        if not slot_id:
            context["error_text"] = "Select a time first."
        else:
            try:
                appointment = booking.book(student.id, int(slot_id), topic)
            except DomainError as refusal:
                context["refusal"] = refusal
            else:
                messages.success(request, f"Booked: {dateformat.format(local(appointment.starts_at), 'l F j, g:i A')}. A confirmation is on its way.")
                return redirect("student_dashboard")

    context["slots"] = availability.slots_on(section, day) if day else []
    return render(request, "student/book.html", context)


@student_only
@require_POST
def cancel(request, appointment_id):
    appointment = booking.get_appointment(appointment_id)
    if appointment.student_id != request.user.id:
        raise Http404
    booking.cancel(appointment_id, request.user.id, "Cancelled by the student.")
    messages.success(request, "Appointment cancelled.")
    return redirect("student_dashboard")


@student_only
@require_POST
def offer_answer(request, proposal_id, answer):
    try:
        if answer == "accept":
            proposals.accept(proposal_id, request.user.id)
            messages.success(request, "New time accepted. Your appointment has moved.")
        else:
            proposals.decline(proposal_id, request.user.id)
            messages.success(request, "Offer declined. Your original appointment is kept.")
    except PermissionError:
        raise Http404
    except DomainError as refusal:
        messages.error(request, f"{refusal.code} {refusal.name}: {refusal.message}")
    return redirect("student_dashboard")


def calendar_feed(request, token):
    """RFC 5545 calendar feed (NFR-7). The token in the URL is the credential; no topics are included (NFR-8)."""
    user = identity.user_by_calendar_token(token)
    if user is None:
        raise Http404
    def utc(moment):
        return moment.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Premium Code//Open Hours//EN", "CALSCALE:GREGORIAN",
             "X-WR-CALNAME:Open Hours"]
    for a in booking.confirmed_for_user_feed(user):
        other = a.student.display_name if user.teaches else a.instructor.display_name
        lines += ["BEGIN:VEVENT", f"UID:appointment-{a.id}@openhours", f"DTSTAMP:{utc(now())}",
                  f"DTSTART:{utc(a.starts_at)}", f"DTEND:{utc(a.ends_at)}",
                  f"SUMMARY:Office hours: {a.section.course.code} with {other}", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return HttpResponse("\r\n".join(lines) + "\r\n", content_type="text/calendar; charset=utf-8")
