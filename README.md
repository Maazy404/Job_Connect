# Job Connects

A campus-exclusive student freelance and micro-job marketplace for Bahria University Islamabad.
The application uses a Flet interface, Django REST Framework API, MongoDB persistence, and
constructor-injected repositories and domain services. Job ranking is selected through the
Strategy pattern (skill-only or weighted skill/rate/rating).

## Requirements

- Python 3.11 or newer
- Docker Desktop (or a MongoDB replica set)
- Install Python dependencies with `python -m pip install -r requirements.txt`

## Start locally on Windows

1. Create a Python 3.11+ virtual environment and install dependencies:

   ```powershell
   py -3.11 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   ```

2. Copy `.env.example` to `.env`. Set a unique `DJANGO_SECRET_KEY` before sharing or deploying.
3. Start the MongoDB replica set with `docker compose up -d`.
4. Initialize sample accounts and listings:

   ```powershell
   python manage.py seed_demo
   ```

5. Start the API:

   ```powershell
   python manage.py runserver 127.0.0.1:8000
   ```

6. In another terminal, launch the Flet web UI:

   ```powershell
   python run_client.py
   ```

The Flet application opens in a browser. Configure `API_BASE_URL` in `.env` if the API is
running on a different host or port.

## Before presenting

Double-click the **Job Connects** shortcut on your Desktop. It starts MongoDB if needed, starts
the API and Flet UI if they are not already running, and opens the app at `http://127.0.0.1:8550`.
Use one of the demo accounts below; the seeded sample data is already available, so you do not
need to run the seed command again for each presentation.

If you need to launch it manually, open PowerShell in the project folder and run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\launch_job_connects.ps1
```

## Demo accounts

All demo accounts use `CampusDemo123!`:

| Role | Email |
|---|---|
| Client | `client@student.bahria.edu.pk` |
| Freelancer | `freelancer@student.bahria.edu.pk` |
| Admin | `admin@student.bahria.edu.pk` |
| Company | `company@example.com` |

Public registration supports student Client/Freelancer and Company accounts. Admin accounts must
be created by an administrator or through the trusted seed process.

Company representatives use the **Company** option on the sign-in screen to register or sign in.
Company registration collects the company type, contact person, email, phone, website, address,
and description. New company accounts can sign in to check their status, but an admin must approve
them from **Company approvals** before they can post jobs.

## Architecture

```text
Flet presentation (app/)
        | JSON over HTTP / Bearer session token
Django REST Framework endpoints (marketplace/views.py)
        | injected service container
Business services (marketplace/services.py)
        | collection repository adapters
MongoDB (PyMongo)
```

MongoDB is used through repositories rather than Django ORM models. Proposal acceptance uses a
MongoDB transaction on replica sets: it changes the job status, creates the contract and held
simulated payment, accepts one proposal, and rejects the remaining proposals as one operation.
Standalone MongoDB is also supported through an atomic job claim and compensating rollback.
The included Docker configuration uses a single-node replica set for full transaction semantics.
If you already run standalone MongoDB on port 27017, set `MONGO_URI=mongodb://localhost:27017`
in `.env` and do not start the Docker MongoDB service on that port.

Application records are stored in the MongoDB database configured by `MONGO_DATABASE`
(`job_connects` by default). This includes users, company approval status and details, profiles,
jobs, messages, and uploaded profile photos (stored as validated data URLs in profile documents).
Before saving a photo, users can pan and zoom it, resize the crop box, and choose a circular or
square preview.

## Tests and checks

```powershell
python manage.py check
python manage.py test marketplace
```

`GET /api/health` reports API/database availability. Payment records and UI notices are simulated;
no real money is transferred.
