# Environment setup (local development)

## Option A — Docker Compose

Requires Docker Desktop (Windows, macOS) or Docker Engine (Linux).

```bash
cp .env.example .env
# Edit .env: set every password, and generate APP_DATA_ENCRYPTION_KEY:
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
docker compose up --build
```

Services: `postgres` (127.0.0.1:5432), `redis` (127.0.0.1:6379), `bootstrap` (creates database and roles, then exits), `migrate` (runs Alembic, then exits), `api` (127.0.0.1:8000), `web` (127.0.0.1:3000), `worker`, `scheduler`.

Open http://localhost:3000 to use the app, or http://localhost:8000/docs for the interactive API docs. Development emails (verification, reset, invitations) appear in the `worker` logs as `dev_email`.

## Option B — without Docker

1. Install Python 3.12+, PostgreSQL 16+ and Redis 7+.
2. Create the database and roles:
   ```bash
   cd backend
   pip install -e ".[dev]"
   BOOTSTRAP_SUPERUSER_URL=postgresql://postgres:<pw>@localhost:5432/postgres \
   BOOTSTRAP_DB_NAME=business_os \
   BOOTSTRAP_MIGRATOR_PASSWORD=<pw1> BOOTSTRAP_APP_PASSWORD=<pw2> BOOTSTRAP_RELAY_PASSWORD=<pw3> \
   python scripts/bootstrap_db.py
   ```
3. Set the `APP_*` variables listed at the bottom of `.env.example`, then:
   ```bash
   alembic upgrade head
   uvicorn app.main:app --reload
   celery -A app.worker.celery_app worker --loglevel=INFO
   celery -A app.worker.celery_app beat --loglevel=INFO
   ```

On Windows, run Celery with `--pool=solo` for local development.

4. Start the web app:
   ```bash
   cd frontend
   npm install
   API_ORIGIN=http://127.0.0.1:8000 npm run dev
   ```
   Open http://localhost:3000. The session cookie is marked Secure; browsers accept that on `localhost` without https.

## Calling the API

- Session cookie `__Host-session` is set by `POST /v1/auth/login`. Browsers accept Secure cookies on `http://localhost`.
- Every POST, PATCH and DELETE sent with the session cookie must include the header `X-Requested-With: fetch` (CSRF defence).
- Send `Idempotency-Key: <unique string>` on create requests that may be retried.

## Running tests

```bash
cd backend
TEST_PG_SUPERUSER_URL=postgresql://postgres:<pw>@localhost:5432/postgres pytest -q
```

The suite creates and drops its own database (`bos_test`).
