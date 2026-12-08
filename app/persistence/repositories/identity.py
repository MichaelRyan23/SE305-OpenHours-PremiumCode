from app.persistence.models import Enrollment, Section, User


def get_user(user_id):
    return User.objects.get(pk=user_id)


def users_by_ids(ids):
    return {u.id: u for u in User.objects.filter(id__in=set(ids))}


def user_by_calendar_token(token):
    return User.objects.filter(calendar_token=token).first()


def sample_accounts():
    return User.objects.filter(is_active=True).exclude(username__startswith="race").order_by("role", "last_name", "first_name")


def is_enrolled(student_id, section_id):
    return Enrollment.objects.filter(student_id=student_id, section_id=section_id, status=Enrollment.Status.ACTIVE).exists()


def sections_for_student(student_id):
    return (
        Section.objects.filter(enrollments__student_id=student_id, enrollments__status=Enrollment.Status.ACTIVE)
        .select_related("course", "instructor")
        .order_by("-kind", "course__code")
    )


def sections_for_instructor(instructor_id):
    return Section.objects.filter(instructor_id=instructor_id).select_related("course").order_by("course__code")


def get_section(section_id):
    return Section.objects.select_related("course", "instructor").get(pk=section_id)


def roster(section_id):
    return (
        Enrollment.objects.filter(section_id=section_id, status=Enrollment.Status.ACTIVE)
        .select_related("student")
        .order_by("student__last_name", "student__first_name")
    )
