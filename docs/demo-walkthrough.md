# Demo walkthrough

A script for a five-minute live demo, followed by things to show if asked.

## Before you start

1. Start the system (`docker compose up`) and open http://localhost:8000.
2. Open **Demo tools** and choose **Reset demo data** so every run starts the same way.
3. Open two browser windows side by side. A normal window and a private window work.
4. Left window: sign in as **Avery Stone**. Right window: sign in as **Blake Rivers**.

## The demo

### 1. A student books a slot (about 1 minute)

- Left window (Avery): **Book**, section SE 305, the Tuesday date.
- Point out: only sections Avery is enrolled in are listed, and each time shows its seats.
- In the right window (Blake), open the same page now, before Avery books.
- Left: select **1:20 to 1:40 PM**, type a topic, **Confirm booking**.
- Say: the screen shows success only after the transaction has committed.

### 2. Two students, one seat (about 2 minutes)

- Right window (Blake): the page still shows 1:20 as open, because it was loaded earlier. Select it and **Confirm booking**.
- Blake gets `E-3.3.1 SLOT_TAKEN`. Say: the request was refused by the database lock, not by what the page showed.
- Click **Join the waitlist for this slot**. Blake is number 1 in line.
- Left (Avery): **Cancel** the appointment.
- Right (Blake): refresh. Blake now holds the appointment. Say: the promotion happened inside the same transaction that released the seat, so nobody else could take it.
- Open **Demo tools**. Run the race test: **20 students, 1 seat, real booking service**. One `CONFIRMED`, nineteen `E-3.3.1`.
- Click **Run without the lock**. The same race overbooks. Say: this is the failure the design prevents.

### 3. An instructor changes availability (about 2 minutes)

- Sign out in the left window and sign in as **Morgan Hale**.
- **Schedule**, then **Change** next to Tuesday. Set 2:00 PM to 4:00 PM. **Preview impact**.
- Point out: three appointments are outside the new time, one is still covered, and nothing has been saved.
- Click **Apply resolutions** with nothing chosen. It is refused with `E-3.4.1`.
- Choose **Keep** for one, **Offer a new time** for one, **Cancel** for one. **Apply resolutions**.
- The schedule shows the new Tuesday time, one appointment marked as outside availability, and one offer waiting.
- Open **Event log**. Every outcome is there, written in the same transaction as the change.

## If you are asked

| Question | What to show |
| --- | --- |
| What does the student who was offered a new time see? | Sign in as that student. The offer is at the top with Accept and Decline. Accepting moves the appointment. |
| What if the student never answers? | **Demo tools, Expire offers**. The held seat is released and the original appointment is kept, marked as an exception. |
| What if more than one seat is in a slot? | Race test with 20 students and 3 seats. Exactly three win. Thursday's SE 305 slots also have two seats. |
| Can a student see another student's topic or notes? | Sign in as any student. No other names, topics or private notes appear. Add a private note as the instructor to prove it. |
| Can a student open an instructor page? | Paste `/instructor/` into a student's browser. The server refuses it (403). |
| What happens if email is down? | Stop the worker (`docker compose stop worker`) and book. The booking still confirms. The message waits in the queue: sign in as **Riley Vance**, **Administration**. |
| Is the history really unchangeable? | As Riley, open **Manage users, sections and rosters**, then Events. There is no edit or delete. The database also refuses it: see `test_the_database_rejects_updates_and_deletes_on_the_event_log`. |
| What about a no-show? | As Morgan Hale, **Appointments and notes**. The past appointment has **Mark no-show**. It is recorded and no penalty is applied. |
| How do advisors work? | Sign in as **Jordan Pike**. Same screens, with an advisee list in place of a class. Avery, Devon and Finley are advisees and can book advising. |
| How does an administrator add a student to a class? | As Riley, **Manage users, sections and rosters**, open a section and add an enrollment. |
| Where is the lock in the code? | `app/business/booking/service.py`, the `book()` function. It is about 25 lines. |
| How do you know it works? | `python manage.py test tests`. The race test runs 20 real threads against PostgreSQL. |

## If something goes wrong

- A page looks stuck or the data is confusing: **Demo tools, Reset demo data**, then sign in again.
- The site will not load: check that Docker Desktop is running and `docker compose up` is still going.
- Have a screen recording of the demo ready as a backup.
