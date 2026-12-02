# Open Hours

Course-aware appointment scheduling for office hours. Students book appointments for the courses they are enrolled in, instructors and advisors publish and change their availability, and administrators manage rosters and roles.

Built by Premium Code (Michael Ryan, Gregory Thomas, Kristian Lopez-Reyes) for SE 305, Fall 2026. This is the first implementation of the design in our Design Document. It is a Django application on PostgreSQL, packaged as one container image.

All data in this project is synthetic. No real student information is included.

## Contents

1. [Quick start with Docker](#1-quick-start-with-docker)
2. [Sign in](#2-sign-in)
3. [A five-minute tour](#3-a-five-minute-tour)
4. [Run without Docker](#4-run-without-docker)
5. [Configuration](#5-configuration)
6. [Run the tests](#6-run-the-tests)
7. [Project layout](#7-project-layout)
8. [What is implemented](#8-what-is-implemented)
9. [Troubleshooting](#9-troubleshooting)

## 1. Quick start with Docker

This is the recommended way to run the project. It starts PostgreSQL, the web application and the notification worker with one command, and nothing else has to be installed.

**You need:** [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Windows, macOS or Linux), running.

From the project folder:

```
docker compose up --build
```

The first run takes a few minutes while images download. When the log shows `Listening at: http://0.0.0.0:8000`, open:

**http://localhost:8000**

The database is created and the demo data is loaded automatically.

| To do this | Run this |
| --- | --- |
| Stop | `Ctrl+C`, then `docker compose down` |
| Stop and erase the database | `docker compose down -v` |
| Use a different port | `PORT=8080 docker compose up` (PowerShell: `$env:PORT=8080; docker compose up`) |
| Reload the starting data | Use **Demo tools, Reset demo data** in the site, or `docker compose exec web python manage.py seed_demo --reset` |

## 2. Sign in

The sign-in page lists every demo account. Click **Sign in** next to a name, or type the username with the password `openhours-demo`.

| Username | Person | Role | Notes |
| --- | --- | --- | --- |
| `avery`, `blake`, `casey` | Avery Stone, Blake Rivers, Casey Lin | Student | No bookings yet. Use these to book. |
| `devon`, `emery`, `finley` | Devon Park, Emery Shaw, Finley Cruz | Student | Each has a Tuesday appointment already. |
| `mhale` | Morgan Hale | Instructor | Teaches SE 305 and CSC 150. Has the Tuesday availability. |
| `tquinn` | Taylor Quinn | Instructor | Teaches CSC 300. |
| `jpike` | Jordan Pike | Advisor | Has an advisee list in place of a class. |
| `riley` | Riley Vance | Administrator | Manages users, sections and rosters. |

To be two people at once, use a second browser or a private window.

## 3. A five-minute tour

These three steps cover the two engineering challenges the project was built around.

**Step 1. A student books a slot.** Sign in as `avery`. Choose **Book**, pick SE 305 and the Tuesday date, select a time with a seat, enter a topic and confirm. The appointment appears under **My appointments**.

**Step 2. Two students, one seat (concurrency).** In a second browser, sign in as `blake` and try to book the same time Avery just took. Blake gets the named refusal `E-3.3.1 SLOT_TAKEN` and an offer to join the waitlist. Join it. Back in Avery's browser, cancel the appointment. Refresh Blake's page: Blake was promoted from the waitlist in the same transaction that released the seat.

To see many requests at once, open **Demo tools** and run the **race test**. Twenty students request one seat at the same instant, each on its own database connection. Exactly one wins. The comparison button runs the same race with no lock and no constraint, and overbooks.

**Step 3. An instructor changes availability (synchronization).** Sign in as `mhale`. On **Schedule**, choose **Change** next to Tuesday and move it from 1:00 to 3:00 PM to 2:00 to 4:00 PM. The preview lists every confirmed appointment the change would affect. Nothing is saved yet. Applying with no choices is refused with `E-3.4.1`. Choose keep, offer a new time, or cancel for each one, then apply. Each appointment now has a recorded outcome, visible in **Event log**. A student who was offered a new time sees the offer when they sign in.

A longer script with likely questions is in [docs/demo-walkthrough.md](docs/demo-walkthrough.md).

## 4. Run without Docker

Use this if Docker is not available.

**You need:** Python 3.10 or newer, and PostgreSQL 14 or newer running on your machine.

**1. Create the database.** In a terminal where `psql` works:

```
psql -U postgres -c "CREATE USER openhours WITH PASSWORD 'openhours' CREATEDB;"
psql -U postgres -c "CREATE DATABASE openhours OWNER openhours;"
```

**2. Install the Python packages.**

macOS or Linux:

```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Windows (PowerShell):

```
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**3. Create the tables and load the demo data.**

```
python manage.py migrate
python manage.py seed_demo
```

**4. Start the web application.**

```
python manage.py runserver
```

Open **http://localhost:8000**.

**5. Start the notification worker (optional, in a second terminal).** It delivers queued messages and expires unanswered reschedule offers. Messages are printed to this terminal; no mail account is needed.

```
python manage.py run_worker
```

If your PostgreSQL uses a different user, password or port, set `DATABASE_URL` before steps 3 to 5 (see Configuration).

## 5. Configuration

Every setting comes from an environment variable and has a working default, so nothing has to be configured for a local run. With Docker Compose, put overrides in a file named `.env` next to `docker-compose.yml`. A template is in `.env.example`.

| Variable | Default | Meaning |
| --- | --- | --- |
| `DATABASE_URL` | `postgresql://openhours:openhours@localhost:5432/openhours` | Where PostgreSQL is. Docker Compose sets this itself. |
| `SECRET_KEY` | a development value | Signing key for sessions. Change it for anything public. |
| `DEBUG` | `true` (Docker: `false`) | Detailed error pages. |
| `DEMO_MODE` | `true` | One-click sign-in, the race test and the data reset. Turn off for real accounts. |
| `ALLOWED_HOSTS` | `*` | Host names the site answers to, comma separated. |
| `TIME_ZONE` | `America/Chicago` | Campus timezone for availability. |
| `PORT` | `8000` | Port on your computer (Docker Compose). |
| `EMAIL_BACKEND` and `EMAIL_*` | print to console | Mail delivery used by the worker. |
| `SLOT_HORIZON_DAYS` | `21` | How far ahead bookable slots are generated. |
| `LOCK_TIMEOUT_MS` | `2000` | Longest a booking waits for a slot lock before `E-3.3.6`. |
| `PROPOSAL_TTL_HOURS` | `48` | How long a reschedule offer holds its seat. |

PowerShell sets a variable with `$env:NAME="value"`; macOS and Linux use `export NAME=value`.

## 6. Run the tests

The tests need a real PostgreSQL, because a mocked database cannot show whether a row lock works. They create and remove their own test database.

```
docker compose exec web python manage.py test tests
```

Without Docker:

```
python manage.py test tests
```

There are 34 tests. They cover the booking race on real threads, the database backstop, the lock timeout, eligibility rules, waitlist promotion, the append-only event log, notification failure, availability changes with keep, reschedule and cancel, expiry of offers, and access control over HTTP.

## 7. Project layout

The repository follows the development view in section 4.4 of the Design Document. Each layer talks only to the layer below it.

```
open-hours/
├── app/
│   ├── presentation/   requests, sign-in, role checks, pages. No rules, no SQL.
│   ├── business/       every rule: booking, waitlist, availability, synchronization
│   ├── persistence/    tables, row locks, transactions, the notification queue
│   ├── worker/         sends queued notifications, expires unanswered offers
│   └── shared/         exception codes and time helpers
├── config/             Django settings, read from environment variables
├── tests/              unit, integration, concurrency, synchronization
├── deploy/             container image and Render blueprint
├── docs/               demo walkthrough and the map from design to code
├── docker-compose.yml
├── requirements.txt
└── manage.py
```

Where each design decision lives in the code is listed in [docs/design-map.md](docs/design-map.md). The two files to read first are `app/business/booking/service.py` (concurrency) and `app/business/synchronization/service.py` (synchronization).

## 8. What is implemented

**Working in this version**

- Sign-in with four roles, checked on the server for every page. Passwords are stored with Argon2id.
- Booking with eligibility rules (enrollment, booking window, weekly limit, overlap) and named exception codes.
- One transaction per booking with a row lock on the slot, backed by database constraints.
- Waitlists, with promotion inside the transaction that releases a seat.
- Availability rules, slot generation, and changes with an impact preview and an explicit outcome for every affected appointment.
- Reschedule offers that hold a seat and expire.
- An append-only event log, enforced by a database trigger.
- A notification queue written inside the transaction and delivered by a separate worker.
- Session notes with private and shared visibility, no-show marking, and a calendar feed (RFC 5545).
- Roster, user and section management through the administration site.

**Not built yet**

- Self-registration, sign-in rate limiting and roster import from a file. Accounts are created in the administration site.
- Group sessions, drop-in queues and topic reports.
- A real mail provider. Messages are printed by the worker.
- Load testing against the two-second target, automated backups, and the five-year retention policy.
- Public deployment. A Render blueprint is in `deploy/render`, but the project has only been run locally.

## 9. Troubleshooting

| Problem | Fix |
| --- | --- |
| `port is already allocated` or the page does not load on 8000 | Another program is using the port. Run with `PORT=8080` and open http://localhost:8080. |
| `Cannot connect to the Docker daemon` | Start Docker Desktop and wait until it says it is running. |
| The page loads but there are no accounts | Run `docker compose exec web python manage.py seed_demo`. |
| `connection refused` or `password authentication failed` without Docker | PostgreSQL is not running, or the user from step 1 was not created. Check `DATABASE_URL`. |
| `permission denied to create database` when running tests | The database user needs `CREATEDB`: `psql -U postgres -c "ALTER USER openhours CREATEDB;"` |
| You want a clean start | **Demo tools, Reset demo data**, or `docker compose down -v` and start again. |
