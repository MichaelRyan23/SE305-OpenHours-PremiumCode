from django.db import migrations

FORWARD = """
CREATE FUNCTION app_event_append_only() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'The event log is append-only: % is not allowed on app_event', TG_OP;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER app_event_no_update_or_delete
    BEFORE UPDATE OR DELETE ON app_event
    FOR EACH ROW EXECUTE FUNCTION app_event_append_only();
"""

REVERSE = """
DROP TRIGGER IF EXISTS app_event_no_update_or_delete ON app_event;
DROP FUNCTION IF EXISTS app_event_append_only();
"""


class Migration(migrations.Migration):
    """ADR-004: the database itself refuses to change or remove a recorded event."""

    dependencies = [("app", "0001_initial")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]
