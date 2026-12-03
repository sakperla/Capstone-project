# Device API

A small modular FastAPI service for registering and managing network devices. Routes handle HTTP requests, the service layer applies device rules, the repository stores data in SQLite, and the events module creates alerts when a device goes offline.

On startup, the app creates a local SQLite database (`netpulse.db`) and its tables if needed. Devices and alerts persist across restarts. The database is relative to the working directory used to start the application. Each request uses a session whose dependency commits on success and rolls back on failure.

## Setup

From the project root, create and activate a virtual environment, then install the dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## Run

Start the development server from the project root:

```bash
uvicorn app.main:app --reload
```

Open [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) for the interactive Swagger UI. The generated OpenAPI document is at [http://127.0.0.1:8000/openapi.json](http://127.0.0.1:8000/openapi.json).

Browser requests are allowed from the default Vite development origins `http://localhost:5173` and `http://127.0.0.1:5173`. Other frontend origins need an explicit CORS configuration or a same-origin proxy. `X-Request-ID` can be supplied and read by the browser.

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
- `PATCH /devices/{device_id}/status` updates a device to `online` or `offline`.
- `GET /alerts` lists offline alerts. An alert is created when an existing device changes from `online` to `offline`.
- `GET /health` returns `{"status":"ok"}`.

Registration requires `device_id`, a nonblank `name`, `device_type`, and `ip_address`. Device types are `router`, `switch`, or `server`; IP addresses must be IPv4. Status defaults to `online` when omitted during registration. Duplicate device IDs return `409`; invalid input returns `422` with field details.

`GET /devices` returns a JSON list sorted by device ID. Optional query parameters can be combined:

- `search`: case-insensitive substring of the device ID, name, or IPv4 address.
- `status`: `online` or `offline`.
- `device_type`: `router`, `switch`, or `server`.
- `limit`: a positive maximum number of results; omitted means no limit.
- `offset`: a nonnegative number of matching results to skip; defaults to `0`.

For example, `/devices?search=branch&status=online&device_type=router&limit=10&offset=0` returns the first ten matching devices. No matches return `[]`; invalid filter or pagination values return `422`.

## Tests

Run the service tests from the project root:

```bash
python -m pytest -q
```
