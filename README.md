# Voxa — Text-to-Speech Studio

Voxa is a local-first text-to-speech app for readers and learners. It pairs a React + Vite interface with a FastAPI API, PostgreSQL-backed accounts and generation history, private MP3 files on local disk, and interchangeable Google Cloud and offline demo TTS providers.

## What it does

- Register and sign in with email and password.
- Generate MP3 audio from text in English (US), Hindi, Marathi, Gujarati, Spanish, French, or German.
- View generation history, play or download audio, favorite items, and delete them.
- Enforce independent 5,000 Unicode code-point and 5,000 UTF-8 byte limits.
- Use an offline fake provider for development without Google credentials or billable calls.

> In `fake` provider mode the downloadable MP3 is a valid, silent test fixture. It is not synthesized speech. The interface labels this mode clearly.

## Architecture

```text
frontend/  React 19 + Vite, JavaScript
backend/   FastAPI, Pydantic Settings, async SQLAlchemy 2, Alembic
           PostgreSQL + asyncpg, Argon2 password hashing, stateless HS256 JWTs
           FakeTTSProvider or GoogleCloudTTSProvider
           Private local MP3 storage (not served as static files)
docs/      Postman v2.1 collection
```

The browser sends authenticated requests to the API. Audio is fetched through the ownership-checked `/api/generations/{id}/audio` endpoint and held in a temporary Blob URL, not exposed through a public static directory.

## Requirements

- Python 3.11 or newer (the project has been verified with Python 3.12)
- Node.js 20.19+ or 22.12+
- PostgreSQL 15+ (PostgreSQL 17 was used for local verification)

## Local setup

### 1. Create PostgreSQL databases

Create separate development and test databases using a PostgreSQL role permitted to connect from your machine:

```sql
CREATE DATABASE tts_app_dev;
CREATE DATABASE tts_app_test;
```

If PostgreSQL is not listening on port `5432`, use its actual port in the backend connection URLs.

### 2. Configure and run the backend

In PowerShell:

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

Edit `backend/.env` with your local PostgreSQL credentials and a private random JWT secret of at least 32 characters. The example uses port `5432`; change the port or user/password to match your local PostgreSQL setup. Keep `.env` private and untracked.

Apply migrations and start the API:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\uvicorn.exe app.main:app --reload
```

The API listens at `http://localhost:8000`. Health check: `http://localhost:8000/api/health`.

#### Optional Google Cloud TTS

The default provider is `fake`. For real speech, configure a readable Google Cloud Text-to-Speech service-account JSON file on the backend host, set `TTS_PROVIDER=google` and `GOOGLE_APPLICATION_CREDENTIALS` in `backend/.env`, and ensure the service account has Text-to-Speech access. The backend validates the credentials and initializes the Google client at startup; it does not silently fall back to fake audio. Never put Google credentials in frontend configuration.

### 3. Run the frontend

In a second PowerShell terminal:

```powershell
cd frontend
npm.cmd install
Copy-Item .env.example .env
npm.cmd run dev
```

Open `http://localhost:5173`. `VITE_API_BASE_URL` defaults to `http://localhost:8000`; it is a public API address, not a secret.

For a production bundle:

```powershell
npm.cmd run build
npm.cmd run preview
```

## API reference

All paths are relative to `http://localhost:8000`. Except for health, endpoints require `Authorization: Bearer <access_token>`.

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Database liveness and sanitized provider status |
| `POST` | `/api/auth/register` | Register `{ "email": "...", "password": "..." }` |
| `POST` | `/api/auth/login` | Issue a 60-minute access token |
| `GET` | `/api/auth/me` | Return the authenticated user |
| `GET` | `/api/voices?language=en-US` | List voices, optionally filtered by language |
| `POST` | `/api/tts` | Create a generation |
| `GET` | `/api/generations?favorites_only=false&limit=50&offset=0` | List the caller's history |
| `GET` | `/api/generations/{id}/audio` | Stream the caller-owned MP3 |
| `PATCH` | `/api/generations/{id}/favorite` | Set `{ "is_favorite": true }` |
| `DELETE` | `/api/generations/{id}` | Delete the caller-owned generation and MP3 (204) |

Example synthesis request:

```json
{
  "text": "A short passage to listen to.",
  "language_code": "en-US",
  "voice_name": "en-US-Fake-Female"
}
```

`POST /api/tts` returns generation metadata, including `id`, counts, `provider_mode`, and file size. Fetch audio separately using the authenticated audio endpoint. The fake provider's voice names are listed by `/api/voices`; Google voice names come from Google Cloud.

## Security and lifecycle decisions

- **Authentication:** passwords are hashed with Argon2. JWTs are signed with HS256, expire after 60 minutes, and are held only in React memory. A reload requires signing in again. Logout clears browser memory; because tokens are stateless and there is no server-side blocklist, a copied token remains valid until expiry.
- **Private audio:** MP3s are stored outside a public static root. The audio route first verifies generation ownership and returns 404 for another user's or a missing file. The frontend fetches it with the Bearer token and uses an object URL; the URL is revoked when audio changes or the player unmounts (including logout).
- **Text limits:** browser and server independently enforce both Unicode code-point count and UTF-8 byte count. Browser code uses `Array.from(text).length` and `TextEncoder`; the API uses Python string length and UTF-8 encoding.
- **Deletion:** disk unlink and database commit are separate operations. Audio unlink is idempotent, so retrying deletion after a database commit failure can remove the remaining row. Audio retrieval returns 404 if a partial failure left a row without its file.
- **Rate limiting:** synthesis is limited to 10 requests per 60 seconds per user and per client IP. A rejected request includes `Retry-After`.
- **Configuration:** backend secrets and Google credentials remain backend-only. Health output does not disclose credential paths.

## Testing and verification

### Backend

The integration test fixture drops and recreates tables in the configured test database. It refuses to run unless `TEST_DATABASE_URL` names the dedicated `tts_app_test` database on a loopback host. Do not point it at development or production data.

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
.\.venv\Scripts\python.exe -m alembic check
```

### Frontend

```powershell
cd frontend
npm.cmd run lint
npm.cmd run build
```

### Manual full-stack flow

With PostgreSQL, the API, and Vite running, register a user, log in, select a language and voice, generate a passage, play/download its Blob audio, favorite it, filter to favorites, delete it, and sign out. In fake mode, verify the player displays the fake-audio notice. `docs/postman_collection.json` includes the corresponding API requests.

## Repository layout

```text
backend/app/             API, providers, services, models, private audio storage
backend/alembic/         PostgreSQL migrations
backend/tests/           Health, auth, provider/storage, and generation tests
frontend/src/            React app, API client, auth context, UI components
docs/postman_collection.json
```
