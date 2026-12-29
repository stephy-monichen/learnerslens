# LearnerLens — Student Attendance & Progress Monitor

A teacher-only Django web application for managing students, daily attendance, academic assessments, dashboard insights, and downloadable daily/weekly/monthly reports.

## Features
- Teacher-only authentication (no student accounts or public registration).
- Student and class management, including class-based attendance, progress and report filters.
- Individual student dashboards with attendance history, assessment averages, work completion tracking, and PDF/Excel reports.
- Student create, edit, delete, search and active/inactive status.
- Attendance marking for an entire class by date: Present, Absent, Leave.
- CSV/Excel imports for student rosters and attendance; CSV/Excel/text-PDF imports for assessment marks.
- Assessment / examination marks with percentage calculation.
- Dashboard cards, seven-day attendance chart and students needing support.
- Daily, weekly (last 7 days) and monthly (current month) report filters.
- PDF and Excel report downloads.
- Student support-risk estimation: Random Forest when enough historical examples exist; transparent rule-based fallback for smaller datasets.

## Requirements
- Python 3.10+
- pip

## Windows setup (VS Code / PowerShell)
1. Open the project root folder (the folder containing `manage.py`) in VS Code.
2. Open Terminal in that folder.
3. Create and activate a virtual environment:

   ```powershell
   py -m venv venv
   .\venv\Scripts\Activate.ps1
   ```

4. Install packages:

   ```powershell
   pip install -r requirements.txt
   ```

5. Create database tables:

   ```powershell
   python manage.py migrate
   ```

6. Create the teacher login:

   ```powershell
   python manage.py createsuperuser
   ```

   Enter a username, email (optional) and password. This is the teacher account used to sign in.

7. Optional: load sample records for testing:

   ```powershell
   python manage.py create_demo_data
   ```

8. Start the application:

   ```powershell
   python manage.py runserver
   ```

9. Open http://127.0.0.1:8000/ and log in using the superuser credentials.

## Main URLs
- `/` — Dashboard
- `/accounts/login/` — Teacher login
- `/students/` — Student records
- `/attendance/` — Attendance records
- `/attendance/mark/` — Mark class attendance
- `/progress/` — Academic progress
- `/reports/` — Report generation
- `/admin/` — Django admin (same teacher/superuser credentials)

## Report definitions
- Daily: today's attendance and assessment records.
- Weekly: last 7 calendar days including today.
- Monthly: the selected calendar month; the current month runs through today.
- PDF and Excel files include student-wise present, absent, leave, attendance percentage and average assessment percentage for the selected period.

## Machine Learning note
The ML feature is an early-warning aid, not a final decision about a student. It uses attendance percentage and average assessment percentage. A Random Forest classifier is trained from the other students' current summary features when at least 10 usable examples and both risk classes are available. With smaller datasets, the system deliberately uses transparent thresholds. For a research-grade model, collect a larger labelled historical dataset, evaluate it on a held-out test set, and avoid using synthetic demo data as evidence of model accuracy.

## Deploy on Render

The repository includes a Render Blueprint (`render.yaml`) and build script (`build.sh`). The Blueprint creates a PostgreSQL database and Django web service, installs dependencies, collects static files, applies database migrations, and generates a private `SECRET_KEY`.

1. Create a GitHub repository for this project and push the project root. Do not commit `.venv`, `.env`, or `db.sqlite3`; they are ignored by `.gitignore`.
2. Sign in to Render, choose **New → Blueprint**, and connect the GitHub repository.
3. Apply the Blueprint from `render.yaml`. In the web service's Environment settings, set `BOOTSTRAP_SUPERUSER_USERNAME`, `BOOTSTRAP_SUPERUSER_PASSWORD`, and optionally `BOOTSTRAP_SUPERUSER_EMAIL`. Use a new, strong password; never put it in GitHub or a LinkedIn post.
4. Trigger a deploy after setting those variables. The build creates the teacher login if it does not already exist. Remove `BOOTSTRAP_SUPERUSER_PASSWORD` from the service environment after the account is created.
5. Open the deployed `onrender.com` address and sign in. The hosted PostgreSQL database starts empty; local SQLite records are not automatically copied.

The deployment uses environment-based `SECRET_KEY`, `DEBUG=False`, PostgreSQL, HTTPS, and WhiteNoise static-file serving. The included Blueprint uses Render's free plans for a portfolio preview: free web services can spin down after 15 minutes idle, and free PostgreSQL databases expire after 30 days. Choose paid plans for a persistent service. Keep the teacher login private. Use sample data for a public portfolio demo; upload real student records only when you have permission and appropriate data protections.

## Add it to LinkedIn

LinkedIn does not host the Django app. Deploy it first, then add the hosted URL to a LinkedIn project:

1. Open your LinkedIn profile and choose **Add section → Add project**.
2. Set the project name to **LearnerLens**, add a short description and skills, and add the Render website URL as media/link if offered.
3. Save the project. You can also create a post with the project link and a screenshot or short demo.
