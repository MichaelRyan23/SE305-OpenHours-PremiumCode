from django.urls import path

from app.presentation.administration import views as administration
from app.presentation.auth import views as auth
from app.presentation.instructor_availability import views as instructor
from app.presentation.queues import views as queues
from app.presentation.session_history import views as history
from app.presentation.student_booking import views as student

urlpatterns = [
    path("", auth.home, name="home"),
    path("login/", auth.login_view, name="login"),
    path("logout/", auth.logout_view, name="logout"),
    path("tools/login/", auth.quick_login, name="quick_login"),

    path("student/", student.dashboard, name="student_dashboard"),
    path("book/", student.book, name="book"),
    path("appointments/<int:appointment_id>/cancel/", student.cancel, name="student_cancel"),
    path("offers/<int:proposal_id>/<str:answer>/", student.offer_answer, name="offer_answer"),
    path("waitlist/join/", queues.join, name="waitlist_join"),
    path("waitlist/<int:entry_id>/leave/", queues.leave, name="waitlist_leave"),
    path("calendar/<str:token>.ics", student.calendar_feed, name="calendar_feed"),

    path("instructor/", instructor.dashboard, name="instructor_dashboard"),
    path("instructor/availability/new/", instructor.rule_new, name="rule_new"),
    path("instructor/availability/<int:rule_id>/change/", instructor.rule_change, name="rule_change"),
    path("instructor/appointments/", history.appointments, name="instructor_appointments"),
    path("instructor/appointments/<int:appointment_id>/note/", history.add_note, name="add_note"),
    path("instructor/appointments/<int:appointment_id>/no-show/", history.no_show, name="no_show"),
    path("instructor/appointments/<int:appointment_id>/cancel/", history.cancel, name="instructor_cancel"),
    path("appointments/<int:appointment_id>/history/", history.history, name="appointment_history"),
    path("events/", history.event_log, name="event_log"),

    path("administration/", administration.administration, name="administration"),
    path("tools/", administration.tools, name="tools"),
    path("tools/expire-offers/", administration.expire_offers, name="tools_expire_offers"),
    path("tools/deliver-notifications/", administration.deliver_notifications, name="tools_deliver_notifications"),
    path("tools/reload-sample-data/", administration.reload_sample_data, name="tools_reload_sample_data"),
]
