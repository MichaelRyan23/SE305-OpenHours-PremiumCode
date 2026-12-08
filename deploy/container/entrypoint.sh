#!/bin/sh
# Starts one of the two runtime roles from the same image.
set -e

echo "Waiting for PostgreSQL..."
until python manage.py migrate --check >/dev/null 2>&1 || python manage.py showmigrations >/dev/null 2>&1; do
  sleep 1
done

case "${1:-web}" in
  web)
    python manage.py migrate --noinput
    # Synthetic accounts, courses and availability, so there is something to sign in to.
    if [ "${LOAD_SAMPLE_DATA:-false}" = "true" ]; then
      python manage.py load_sample_data
    fi
    exec gunicorn config.wsgi:application --bind "0.0.0.0:${PORT:-8000}" --workers 2 --threads 8 --timeout 60
    ;;
  worker)
    # Wait until the web role has created the tables.
    until python manage.py migrate --check >/dev/null 2>&1; do sleep 1; done
    exec python manage.py run_worker
    ;;
  *)
    exec "$@"
    ;;
esac
