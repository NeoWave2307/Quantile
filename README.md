# Quantile

Quantile is a student early-warning and mentoring dashboard. It brings together student attendance, assessment performance, engagement records, and model-generated risk snapshots so students and mentors can review academic progress and identify where a check-in may be useful.

> **Note:** Quantile's risk output is an automated screening signal for mentor review. It is not a diagnosis or a final judgement about a student.

## Features

### Student dashboard
- View the latest risk tier and model risk score, when available.
- Review risk snapshots across fortnights.
- View attendance records by fortnight.
- Review assessment marks by subject and assessment type.
- View recorded academic, creative, and sports strengths and engagement activities.
- Read mentor comments.
- Enter the current fortnight's attendance and assessment data when the semester is open.

### Mentor dashboard
- View the student cohort and risk-tier counts.
- Compare students using attendance, average score, and risk status.
- Open an individual student's dashboard.
- Review attendance, assessment, engagement, and risk history.
- Add or update mentor comments.

### Visualisations
The dashboards use Chart.js to display:
- Student attendance by fortnight.
- Student assessment performance by subject.
- Student strength profile.
- Student model risk-score history.
- Cohort risk-tier distribution.
- Cohort attendance and average scores grouped by risk tier.

Charts use data returned by the existing API. They do not generate substitute or placeholder student records.

## Technology

- **Backend:** Python, FastAPI
- **Database:** PostgreSQL
- **Database access:** psycopg2
- **Data processing:** pandas
- **Authentication:** JWT
- **Frontend:** HTML, CSS, JavaScript
- **Charts:** Chart.js

## Project structure

```text
backend/
├── app/
│   ├── auth.py
│   ├── config.py
│   ├── db.py
│   ├── main.py
│   ├── schemas.py
│   ├── ml/
│   │   ├── live_schema.json
│   │   └── model_f6.joblib
│   ├── routers/
│   │   ├── auth_routes.py
│   │   ├── mentor_routes.py
│   │   └── student_routes.py
│   └── services/
│       ├── comments.py
│       ├── data_access.py
│       ├── fn6.py
│       └── scoring.py
├── pipeline/
│   └── early_warning_pipeline.py
├── scripts/
│   ├── close_semester.py
│   ├── load.py
│   └── reset_demo.py
├── static/
│   └── index.html
└── requirements.txt
```

## Setup

### 1. Requirements

Install or prepare:

- Python 3.11
- PostgreSQL
- A PostgreSQL database named `quantile`
- PowerShell (for the environment-variable commands below)

### 2. Create and activate a virtual environment

From the `backend` directory:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation, use an approved execution-policy setting for your environment, or activate the environment using your usual Python workflow.

### 3. Install dependencies

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Configure environment variables

**POWERSHELL — REDO EVERY TIME YOU OPEN A NEW TERMINAL SESSION:**

```powershell
$env:QUANTILE_DB = "host=localhost port=5432 dbname='quantile db' user=postgres password='YOUR_PASSWORD'"
$env:QUANTILE_SECRET = "A_LONG_SENTENCE"
```

Replace `YOUR_PASSWORD` with the password for your local PostgreSQL `postgres` user. Replace `A_LONG_SENTENCE` with a long, private secret used to sign JWT tokens.

These variables are session-specific in PowerShell. Set them again whenever you open a new terminal session before starting the application.

### 5. Prepare the database

Make sure PostgreSQL is running and that the database configured in `QUANTILE_DB` already exists.

The repository includes database scripts under `scripts/`. Review the relevant script before running it. In particular, **`scripts/load.py` drops and recreates tables as part of its setup**; do not run it against a database containing data you need to keep.

If you are setting up a fresh demo database, use the project's intended initialisation/seed workflow.

## Run the application

From the `backend` directory, with the virtual environment active and environment variables set:

```powershell
uvicorn app.main:app --reload
```

Wait until the terminal reports that application startup is complete.

Then open the application through the local server:

**http://127.0.0.1:8000/**

Do not open `static/index.html` by double-clicking it or using a `file:///` URL. The frontend sends API requests such as `/login`; it must be served through FastAPI so those requests reach the backend.

FastAPI's interactive API documentation is available at:

**http://127.0.0.1:8000/docs**

## Demo login

The demo seed data uses the following credentials:

| Role | Email | Password |
|---|---|---|
| Mentor | `mentor@quantile.demo` | `demo1234` |
| Student (`STU004`) | `stu004@quantile.demo` | `demo1234` |

Use these credentials only with the local demo database. Change or remove demo credentials before deploying the application in a real environment.

## Important notes

- Keep `QUANTILE_DB` and `QUANTILE_SECRET` out of source control.
- Do not commit `.env` files, database passwords, production secrets, or real student information.
- Use a strong, private `QUANTILE_SECRET`; do not rely on the development fallback secret.
- The Chart.js script is loaded from a CDN, so the browser needs an internet connection to load the charts.
- The semester-closing workflow can affect whether current-fortnight entries remain editable. Review the relevant script before running it.
- Risk tiers and scores should be interpreted alongside the underlying records and mentor review.

## Development

Run the application from the `backend` directory:

```powershell
uvicorn app.main:app --reload
```

With `--reload`, FastAPI restarts the development server when backend source files change. Refresh the browser after frontend changes to `static/index.html`.
