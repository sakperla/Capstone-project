# Device API

A small modular FastAPI service for registering and managing network devices. Routes handle HTTP requests, the service layer applies device rules, the repository stores data in SQLite, and the events module creates alerts when a device goes offline.

On startup, the app creates a local SQLite database (`netpulse.db`) and its tables if needed. Devices and alerts persist across restarts. The database is relative to the working directory used to start the application. Each request uses a session whose dependency commits on success and rolls back on failure.

The startup metadata also creates a `users` table if it is absent, without replacing existing device or alert tables. Usernames are uniquely indexed (SQLite's default case-sensitive comparison); roles are constrained to `admin` or `viewer`. Users have an Argon2 password hash, an active flag and a UTC creation time. `create_all()` creates missing tables but does not migrate existing ones.

See the [security assessment](../SECURITY_ASSESSMENT.md) for the current security boundaries and review items.

## Setup

From the project root, create and activate a virtual environment, then install the dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

The backend reads `JWT_SECRET_KEY` and `CORS_ORIGINS` from the process environment or backend `.env` (environment values take precedence). If the signing key is absent, it generates a cryptographically random local key in `.env`, creating a new file with owner-only permissions; existing files are not replaced. Do not copy the placeholder as a real key. For deployments, provide a strong, independently generated secret through a secure secret manager and protect it; rotating it invalidates issued tokens. Configure `CORS_ORIGINS` as a comma-separated list of exact frontend origins. See [.env.example](.env.example). The local default allows only `http://localhost:5173` and `http://127.0.0.1:5173`.

No users are created automatically. For local demos only, set distinct `DEMO_ADMIN_PASSWORD` and `DEMO_VIEWER_PASSWORD` values in the ignored backend `.env` file (12-1024 characters each). Set these privately on your machine, never in chat, source control, or command-line arguments. Keep the existing signing key intact. See [.env.example](.env.example) for names; replace its placeholders rather than using them as passwords.

From the backend directory, run `python -m scripts.seed_users`. It creates active `demo-admin` and `demo-viewer` accounts with Argon2 hashes and the respective roles. Repeating the command skips existing usernames without changing their hash, role, or active status; changing `.env` later does not change existing passwords. Both password settings are validated before any database writes. The script uses the same working-directory-relative SQLite database as the app and does not replace devices or alerts. Demo accounts and their local plaintext `.env` passwords are not a production provisioning solution; protect the file and remove demo accounts before deployment. The React frontend keeps the bearer token and profile in memory and signs out on reload or logout.

## Authentication and authorization

`POST /auth/login` accepts JSON `{"username": "...", "password": "..."}` and returns a bearer token. Supply it as `Authorization: Bearer <token>`; `GET /auth/me` returns the active user's profile without the password hash. Tokens use HS256 and expire after 30 minutes. Each request checks that the user still exists, is active and has the current role. Invalid credentials or tokens return a generic 401 with `WWW-Authenticate: Bearer`; insufficient permissions return 403.

| Route | Access |
| --- | --- |
| `GET /health`, local docs and OpenAPI, `POST /auth/login` | Public |
| `GET /auth/me` | Active authenticated user |
| `GET /devices`, `/devices/summary`, `/devices/{device_id}`, `/devices/{device_id}/probe`, `/alerts`, `/analytics/devices` | Active admin or viewer |
| `POST /devices`, `PATCH /devices/{device_id}/status` | Active admin only |

The probe is simulated, does not contact devices and does not change devices or alerts. CORS is not authentication. Use HTTPS and configure rate limiting, secret management and deployment access controls before production.

## Run

Start the development server from the project root:

```bash
uvicorn app.main:app --reload --port 8001
```

Open [http://127.0.0.1:8001/docs](http://127.0.0.1:8001/docs) for the interactive Swagger UI. The generated OpenAPI document is at [http://127.0.0.1:8001/openapi.json](http://127.0.0.1:8001/openapi.json).

Browser requests are allowed from the configured frontend origins or through a same-origin proxy. CORS permits the `Authorization`, `Content-Type`, and `X-Request-ID` request headers. `X-Request-ID` can be supplied and read by the browser.

Run the standalone asynchronous probe timing demo from the project root (no database or API server required):

```bash
python -m examples.async_probe_demo
```

Demonstrate create, read, update, and delete with a separate temporary SQLite database:

```bash
python -m examples.sqlite_crud_demo
```

The demo deletes only its temporary sample device; there is no public delete endpoint.

## Endpoints

- `POST /devices` registers a device and returns `201`.
- `GET /devices` lists registered devices.
- `GET /devices/summary` returns device totals, status counts, and sorted unique device types.
- `GET /devices/{device_id}` retrieves a device.
- `GET /devices/{device_id}/probe` returns a simulated probe result.
- `PATCH /devices/{device_id}/status` updates a device to `online` or `offline`.
- `GET /alerts` lists offline alerts. An alert is created when an existing device changes from `online` to `offline`.
- `GET /health` returns `{"status":"ok"}`.
- `GET /analytics/devices` returns device and alert analytics.

Registration requires `device_id`, a nonblank `name`, `device_type`, and `ip_address`. IDs are 1-64 ASCII letters, digits, underscores or hyphens; names are at most 128 characters. Device types are `router`, `switch`, or `server`; IP addresses must be IPv4. Status defaults to `online` when omitted during registration. Duplicate device IDs return `409`; invalid input returns `422` with field details that do not echo the submitted values.

`GET /devices` returns a JSON list sorted by device ID. Optional query parameters can be combined:

- `search`: case-insensitive substring of the device ID, name, or IPv4 address, at most 128 characters.
- `status`: `online` or `offline`.
- `device_type`: `router`, `switch`, or `server`.
- `limit`: maximum number of results, from 1 to 100.
- `offset`: a nonnegative number of matching results to skip. When supplied without `limit`, the default page size is 20, including when `offset=0`.

If neither `limit` nor `offset` is supplied, all matches are returned.

For example, `/devices?search=branch&status=online&device_type=router&limit=10&offset=0` returns the first ten matching devices. No matches return `[]`; invalid filter or pagination values return `422`.

### Device analytics

`GET /analytics/devices` returns total, online, and offline device counts, the number of online routers or switches (`online_network_devices`), and counts grouped by device type and status. `alert_counts_per_device` includes devices with no alerts; `repeated_alert_devices` contains devices with more than one alert, ordered by count descending and device ID. `latest_alerts` contains the latest alert for each existing device, ordered newest first; equal timestamps use the higher alert ID. All stored alerts count toward `total_alerts`, including any whose device no longer exists, but per-device lists and latest alerts include only existing devices. Empty databases return zero counts and empty lists.

## Seed demo devices

From the backend project directory, run:

```bash
python -m scripts.seed_devices
```

The script uses the same working-directory-relative SQLite database as the app and reports inserted and skipped counts. It skips records whose demo name or IP address already exists, without modifying existing records. New records receive generated device IDs and their listed initial statuses; initial offline records do not create alerts.

### Demo alert analytics

To add clearly marked demo alerts for existing device IDs, run from the backend directory:

```bash
python -m scripts.demo_alerts seed --device-id EXISTING_ID --other-device-id ANOTHER_EXISTING_ID
```

The second ID is optional. Repeating the same command skips existing demo markers; using different IDs for existing markers fails rather than moving them. Each seed or cleanup command creates and prints a SQLite backup alongside the working-directory-relative `netpulse.db` before writing. To remove only this script's exact demo markers, run:

```bash
python -m scripts.demo_alerts cleanup
```

## Tests

Run the service tests from the project root:

```bash
python -m pytest -q
```
