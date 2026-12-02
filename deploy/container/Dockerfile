# One image, two roles: the web process and the notification worker (physical view, section 4.5).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /srv/open-hours

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
# Strip Windows line endings in case the repository was checked out on Windows.
RUN sed -i 's/\r$//' deploy/container/entrypoint.sh \
    && chmod +x deploy/container/entrypoint.sh \
    && SECRET_KEY=build-only python manage.py collectstatic --noinput

EXPOSE 8000
ENTRYPOINT ["deploy/container/entrypoint.sh"]
CMD ["web"]
