from datetime import datetime, time

from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render

from app.business import availability, identity
from app.business.booking import service as booking
from app.business.synchronization import proposals
from app.business.synchronization import service as sync
from app.business.synchronization.service import Change
from app.presentation.auth.guards import teaching_only
from app.shared.errors import DomainError
from app.shared.time import now

DAYS = list(enumerate(availability.DAY_NAMES))


@teaching_only
def dashboard(request):
    me = request.user
    return render(request, "instructor/dashboard.html", {
        "upcoming": booking.upcoming_for_instructor(me.id, now()),
        "rules": availability.rules_for_instructor(me.id),
        "offers": proposals.pending_for_instructor(me.id),
        "sections": identity.sections_for_instructor(me.id),
    })


def _clock(text):
    return time.fromisoformat(text)


@teaching_only
def rule_new(request):
    sections = identity.sections_for_instructor(request.user.id)
    if request.method == "POST":
        try:
            section = next(s for s in sections if str(s.id) == request.POST.get("section"))
            start, end = _clock(request.POST["start"]), _clock(request.POST["end"])
            if start >= end:
                raise ValueError("The end time must be after the start time.")
            availability.create_rule(request.user.id, section.id, int(request.POST["day"]), start, end,
                                     int(request.POST.get("slot_minutes", 20)), int(request.POST.get("capacity", 1)))
        except (StopIteration, KeyError, ValueError) as problem:
            messages.error(request, f"Could not save: {problem}" if str(problem) else "Could not save: check the form.")
        else:
            messages.success(request, "Availability published. Students can book these times now.")
            return redirect("instructor_dashboard")
    return render(request, "instructor/rule_new.html", {"sections": sections, "days": DAYS})


@teaching_only
def rule_change(request, rule_id):
    """Three steps on one URL: the edit form, the impact preview, then apply."""
    rule = availability.get_rule(rule_id)
    if rule.instructor_id != request.user.id or not rule.active:
        raise Http404
    if request.method != "POST":
        return render(request, "instructor/rule_change.html", {"rule": rule, "days": DAYS})

    try:
        if request.POST.get("remove") == "1":
            change = Change(remove=True)
        else:
            change = Change(day_of_week=int(request.POST["day"]), start_time=_clock(request.POST["start"]), end_time=_clock(request.POST["end"]))
            if change.start_time >= change.end_time:
                raise ValueError
    except (KeyError, ValueError):
        messages.error(request, "Check the day and times: the end must be after the start.")
        return render(request, "instructor/rule_change.html", {"rule": rule, "days": DAYS})

    refusal = None
    if request.POST.get("step") == "apply":
        resolutions = {}
        for key, action in request.POST.items():
            if key.startswith("action_") and action:
                appointment_id = int(key.removeprefix("action_"))
                when = request.POST.get(f"when_{appointment_id}")
                resolutions[appointment_id] = (action, datetime.fromisoformat(when) if action == sync.RESCHEDULE and when else None)
        try:
            sync.apply(rule.id, change, resolutions, request.POST.get("fingerprint", ""), request.user.id)
        except DomainError as raised:
            refusal = raised  # E-3.4.1 or E-3.4.5: show a fresh preview with the reason
        else:
            messages.success(request, "Availability updated. Every affected appointment has a recorded outcome.")
            return redirect("instructor_dashboard")

    preview = sync.preview(rule.id, change)
    chosen = {key: value for key, value in request.POST.items() if key.startswith(("action_", "when_"))}
    for impact in preview.impacts:
        impact.chosen_action = chosen.get(f"action_{impact.appointment.id}", "")
        impact.chosen_when = chosen.get(f"when_{impact.appointment.id}", "")
        impact.options = [(c.isoformat(), c) for c in impact.candidates]
    taken = {i.chosen_when for i in preview.impacts if i.chosen_when}
    for impact in preview.affected:  # default each row to a different time, so two offers never collide
        if not impact.chosen_when:
            impact.chosen_when = next((value for value, _ in impact.options if value not in taken), "")
            taken.add(impact.chosen_when)
    return render(request, "instructor/preview.html", {
        "rule": rule, "change": change, "preview": preview, "refusal": refusal,
        "new_day": availability.DAY_NAMES[change.day_of_week] if not change.remove else None,
    })
