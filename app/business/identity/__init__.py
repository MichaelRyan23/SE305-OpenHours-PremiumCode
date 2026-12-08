"""Who a user is and what they may see."""
from app.persistence.repositories import identity as repo

get_user = repo.get_user
users_by_ids = repo.users_by_ids
user_by_calendar_token = repo.user_by_calendar_token
sample_accounts = repo.sample_accounts
is_enrolled = repo.is_enrolled
sections_for_student = repo.sections_for_student
sections_for_instructor = repo.sections_for_instructor
get_section = repo.get_section
roster = repo.roster
