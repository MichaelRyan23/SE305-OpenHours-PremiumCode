# Open Hours

Open Hours is a course-aware web application for booking office hours. Students book appointments for the courses they are enrolled in, instructors and advisors publish and change their availability, and administrators manage users, sections and rosters.

Built by Premium Code (Michael Ryan, Gregory Thomas, Kristian Lopez-Reyes) for SE 305: Foundations of Software Engineering, Fall 2026.

It is a Django (Python) application on a PostgreSQL database, packaged as one container image that runs in two roles: the web application and a notification worker. It implements the design in our Design Document.

All data that ships with this project is synthetic. No real student information is included.

## Contents

1. [Install](#1-install)
2. [Configure](#2-configure)
3. [Run](#3-run)
4. [Sign in and use it](#4-sign-in-and-use-it)
5. [Run the tests](#5-run-the-tests)
6. [Run without Docker](#6-run-without-docker)
7. [Project layout](#7-project-layout)
8. [What is implemented](#8-what-is-implemented)

## 1. Install

The only thing to install is [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Windows, macOS or Linux). Docker provides PostgreSQL, Python and every package the application needs, so none of those have to be installed separately.

1. Install Docker Desktop and start it. Wait until it shows that the engine is running.
2. Download this project (unzip the ZIP file, or clone the repository).
3. Open a terminal in the project folder. This is the folder that contains `docker-compose.yml`.

If Docker cannot be used, see [Run without Docker](#6-run-without-docker).

## 2. Configure

Nothing has to be configured for a local run. Every setting has a working default, and you can go straight to [Run](#3-run).

To change a setting, copy `.env.example` to a new file named `.env` in the project folder, edit the value, and start the application again. All settings are environment variables.

| Variable | Default | Meaning |
| --- | --- | --- |
| `PORT` | `8000` | Port on your computer where the site is served (Docker Compose). |
| `LOAD_SAMPLE_DATA` | `true` | Loads the sample accounts, courses and availability the first time the application starts (Docker Compose). Set to `false` to start with an empty database. |
| `EVALUATION_TOOLS` | `false` | Adds one-click sign-in for the sample accounts and an Evaluation tools page for administrators. |
| `TIME_ZONE` | `America/Chicago` | Campus time zone used for availability. |
| `SECRET_KEY` | a development value | Signing key for sessions. Change it for anything public. |
| `DEBUG` | `false` with Docker, `true` without | Detailed error pages. |
| `ALLOWED_HOSTS` | `*` | Host names the site answers to, comma separated. |
| `DATABASE_URL` | `postgresql://openhours:openhours@localhost:5432/openhours` | Where PostgreSQL is. Docker Compose sets this itself. |
| `EMAIL_BACKEND` and `EMAIL_*` | print to the worker's log | Mail delivery used by the notification worker. No mail account is needed. |
| `SLOT_HORIZON_DAYS` | `21` | How far ahead bookable slots are generated. |
| `LOCK_TIMEOUT_MS` | `2000` | Longest a booking waits for a slot lock before it is refused with `E-3.3.6`. |
| `PROPOSAL_TTL_HOURS` | `48` | How long a reschedule offer holds its seat. |

If you start with an empty database (`LOAD_SAMPLE_DATA=false`), create the first administrator with `docker compose exec web python manage.py createsuperuser`. That account can then add users, sections and rosters in the site.

## 3. Run

From the project folder:

```
docker compose up --build
```

The first run takes a few minutes while Docker downloads what it needs. It then starts three containers: the database, the web application and the notification worker. The database tables are created and the sample data is loaded automatically.

When the log shows `Listening at: http://0.0.0.0:8000`, open this address in a browser:

**http://localhost:8000**

| To do this | Run this |
| --- | --- |
| Stop | `Ctrl+C` in the terminal, then `docker compose down` |
| Start again later | `docker compose up` |
| Stop and erase the database | `docker compose down -v` |
| Use a different port | Put `PORT=8080` in `.env`, start again, and open http://localhost:8080 |
| Erase everything and load the sample data again | `docker compose exec web python manage.py load_sample_data --reset` |

## 4. Sign in and use it

Sign in with one of the sample accounts below. Every sample account uses the password `openhours-sample`.

| Username | Person | Role | Notes |
| --- | --- | --- | --- |
| `avery`, `blake`, `casey` | Avery Stone, Blake Rivers, Casey Lin | Student | No upcoming appointments. Use these to book. |
| `devon`, `emery`, `finley` | Devon Park, Emery Shaw, Finley Cruz | Student | Each already has an appointment next Tuesday. |
| `mhale` | Morgan Hale | Instructor | Teaches SE 305 and CSC 150. Owns the Tuesday availability. |
| `tquinn` | Taylor Quinn | Instructor | Teaches CSC 300. |
| `jpike` | Jordan Pike | Advisor | Has an advisee list in place of a class. |
| `riley` | Riley Vance | Administrator | Manages users, sections and rosters. Sees the notification queue and the event log. |

To be two people at the same time, use a second browser or a private window.

## 5. Run the tests

With the application running, in a second terminal:

```
docker compose exec web python manage.py test tests
```

There are 36 tests, and the run ends with `OK`. They cover the booking race on real threads, the database constraint that backs up the lock, the lock timeout, eligibility rules, waitlist promotion, the append-only event log, notification failure, availability changes with keep, reschedule and cancel, expiry of offers, and access control over HTTP.

The tests use a real PostgreSQL database, because a mocked database cannot show whether a row lock works. They create and remove their own test database and do not touch the application's data. Two lines that begin with `E-3.3.8 notification ... failed` appear during the run. They are expected: one test turns the mail provider off on purpose.

## 6. Run without Docker

Use this only if Docker is not available.

**You need:** Python 3.10 or newer, and PostgreSQL 14 or newer running on your computer.

**1. Create the database.** In a terminal where `psql` works:

```
psql -U postgres -c "CREATE USER openhours WITH PASSWORD 'openhours' CREATEDB;"
psql -U postgres -c "CREATE DATABASE openhours OWNER openhours;"
```

**2. Install the Python packages.**

Windows (PowerShell):

```
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

macOS or Linux:

```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**3. Create the tables and load the sample data.**

```
python manage.py migrate
python manage.py load_sample_data
```

**4. Start the web application.**

```
python manage.py runserver
```

Open **http://localhost:8000**.

**5. Start the notification worker in a second terminal.** It delivers queued messages and expires unanswered reschedule offers. Messages are printed in this terminal.

```
python manage.py run_worker
```

**6. Run the tests.**

```
python manage.py test tests
```

If your PostgreSQL uses a different user, password or port, set `DATABASE_URL` before step 3. PowerShell sets a variable with `$env:NAME="value"`; macOS and Linux use `export NAME=value`.

## 7. Project layout

The code is organized in the three layers of our architecture (presentation, business, persistence), plus the notification worker. Each layer talks only to the layer below it.

| Path | What is in it |
| --- | --- |
| `app/presentation/` | Requests, sign-in, role checks and pages. No rules and no SQL. |
| `app/business/` | Every rule: booking, waitlist, availability, synchronization, session notes. |
| `app/persistence/` | Tables, row locks, transactions, the event log and the notification queue. |
| `app/worker/` | Sends queued notifications and expires unanswered reschedule offers. |
| `app/shared/` | Exception codes and time helpers. |
| `config/` | Django settings, read from environment variables. |
| `tests/` | Unit, integration, concurrency and synchronization tests. |
| `deploy/` | The container image (`deploy/container`) and a Render hosting blueprint (`deploy/render`). |
| `docs/design-map.md` | Where each decision and view in the Design Document lives in the code. |
| `docker-compose.yml` | Runs the database, the web application and the worker together. |
| `requirements.txt` | Python packages. |
| `manage.py` | Django's command-line entry point. |

## 8. What is implemented

**Working in this version**

- Sign-in with four roles (student, instructor, advisor, administrator), checked on the server for every page. Passwords are stored with Argon2id.
- Booking with eligibility rules (enrollment, booking window, weekly limit, overlap) and named exception codes.
- One transaction per booking with a row lock on the slot, backed by database constraints.
- Waitlists, with promotion inside the transaction that releases a seat.
- Availability rules, slot generation, and availability changes with an impact preview and an explicit outcome for every affected appointment.
- Reschedule offers that hold a seat and expire.
- An append-only event log, enforced by a database trigger.
- A notification queue written inside the booking transaction and delivered by a separate worker.
- Session notes with private and shared visibility, no-show marking, and a calendar feed in the iCalendar format (RFC 5545).
- User, section and roster management for administrators.

**Not built yet**

- Self-registration, sign-in rate limiting, and roster import from a file. Accounts are created by an administrator.
- Group sessions, drop-in queues and topic reports.
- A real mail provider. The worker prints each message to its log.
- Load testing against the two-second response target, automated backups, and the five-year retention policy.
- Public hosting. A Render blueprint is included in `deploy/render`, but the project has only been run locally so far.
