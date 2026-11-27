# NOVIX — AI Hospital Appointment Booking

Build4Karnataka Hackathon · PS 1: Plug-and-Play AI Appointment Booking Agent

A full-stack prototype with a React + TypeScript frontend, Flask REST API, SQLite persistence, JWT authentication, doctor directory, multilingual symptom routing, appointment booking, invoice PDFs, patient history, report uploads and clinic administration.

> **Prototype / safety note:** Demo records and doctor availability are fictional. The assistant routes patients to departments; it does not diagnose or prescribe. This is not a production medical-record system. Before real deployment, complete a security/privacy review, configure HTTPS, backups, retention policies, audit logging, clinic verification, and applicable Indian healthcare/data-protection compliance. Do not use demo patient data for real care.

## Stack

- Frontend: React 18, TypeScript, Vite, CSS
- Backend: Python 3.10+, Flask, Flask-SQLAlchemy, Flask-JWT-Extended
- Database: SQLite (persistent local file)
- Invoice generation: ReportLab
- Optional AI: OpenAI Chat Completions API via `OPENAI_API_KEY`; local multilingual phrase/synonym fallback works without a key.

## Run locally

### 1. Backend

```bash
cd backend
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # Windows: copy .env.example .env
# Edit .env and set strong SECRET_KEY and JWT_SECRET_KEY values.
flask --app app seed
python app.py
```

Backend: `http://localhost:5000` — health check: `http://localhost:5000/api/health`

Seed data creates one fictional Bengaluru demo clinic, 30 doctors (2 in each of 14 requested departments plus Family Medicine), one demo admin and one demo patient. Seeding is idempotent and will not overwrite existing data.

**Demo patient:** `patient@novix.demo` / `Patient@12345`  
**Demo clinic admin:** `admin@novix.demo` / `Admin@12345`

The seeded admin can add clinics and doctors. To give a doctor a login, call the authenticated `POST /api/admin/demo-doctor-user` endpoint with `{ "doctorId": "DOC-...", "email": "doctor@example.com", "password": "a-strong-password" }`. This creates a doctor account linked to that doctor profile. The endpoint requires an admin JWT.

### 2. Frontend

In a second terminal:

```bash
cd frontend
npm install
cp .env.example .env   # Windows: copy .env.example .env
npm run dev
```

Open `http://localhost:5173`. `VITE_API_URL` defaults to `http://localhost:5000/api`.

### 3. Optional multilingual LLM routing

Set `OPENAI_API_KEY` in `backend/.env` and optionally `OPENAI_MODEL` (defaults to `gpt-4o-mini`), then restart Flask. Without an API key, a local phrase/synonym router handles common symptom expressions, including the requested Kannada/Hindi/Telugu/Tamil romanized examples. LLM output is restricted to known departments and never returns a diagnosis. The language selector controls the response language for the six included UI language choices.

## Implemented user journeys

1. Patient registers or signs in; password hashes are stored, JWT protects private APIs.
2. Patient describes a concern; assistant returns department routing and actual available doctor records from SQLite.
3. Patient chooses a doctor/date/slot and books; backend re-checks the slot and a partial unique index prevents two active bookings for one doctor/time. Cancelled slots can be booked again.
4. Booking automatically creates one invoice record. The patient sees confirmation and can download a generated PDF invoice. Demo payment status is Pending by default.
5. Patient dashboard lists appointments, supports cancellation, and provides report upload and medical history access.
6. Doctor dashboard lists linked doctor's appointments; doctors can open patient history, upload reports, record consultation notes/observations/diagnosis/prescription/follow-up and complete the appointment.
7. Admin dashboard can register clinics, add doctors and deactivate doctors. Newly added active doctors are immediately included in directory and AI routing.
8. Emergency page displays India's 112 emergency number and only lists clinic contacts that are explicitly configured as verified.

## Main API routes

- `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`
- `GET /api/departments`, `GET /api/doctors`, `POST /api/assistant`
- `POST /api/appointments`, `GET /api/appointments/mine`, `PATCH /api/appointments/<id>`
- `GET /api/dashboard/doctor`, `GET /api/patients/<patient_id>/history`
- `POST /api/consultations`, `POST /api/reports`, `GET /api/reports/<id>/download`
- `GET /api/invoices/mine`, `GET /api/invoices/<id>/pdf`
- `GET/POST /api/admin/clinics`, `POST /api/admin/doctors`, `PATCH /api/admin/doctors/<id>`, `GET /api/admin/appointments`
- `GET /api/emergency`

## Data and storage

SQLite data is stored in Flask's instance directory by default. Uploaded reports are stored under `backend/uploads/`; the database stores the report metadata and patient link. Back up both the SQLite database and uploads directory together. Keep these files out of public web roots and configure encrypted storage/backup before production.

## Important production hardening still required

- Replace demo seed credentials and rotate all secrets; use a managed secret store.
- Remove demo-only routes and seed data from production builds.
- Add email/phone verification, password reset, rate limiting, MFA for staff, account lockout and audit logs.
- Enforce clinic tenancy on every admin route (the hackathon demo uses a global admin role).
- Add consent, access logs, encrypted file/object storage, antivirus scanning, retention/deletion workflows and encrypted backups.
- Add a verified appointment reminder channel and a real payment gateway only after compliance review.
- Verify doctor credentials, clinic identity, availability, emergency phone numbers and package pricing before publishing them.
- Add automated tests, monitoring, database migrations and deployment configuration.
