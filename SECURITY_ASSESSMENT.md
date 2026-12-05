# NetPulse security assessment

Scope: FastAPI backend and React frontend in this workspace; not a penetration
test or deployment assessment. The Prompt 1 baseline was 70 passing tests
(reference: 54), followed by 77 after the user foundations were added.
After authentication changes, 97 backend tests passed and the frontend
production build passed. Backend tests emitted one Starlette TestClient/httpx
deprecation warning. The frontend build was directed outside the project root,
which produced Vite's expected warning that the output would not be emptied.
After the frontend login work, 97 backend tests passed and the frontend build
passed again. Browser checks exercised unauthenticated and mocked role/error
flows; a real successful login remains unverified because no users are seeded.
After adding the demo seed script, **105 backend tests passed** and the frontend
build passed. Isolated tests cover seed idempotency, invalid seed settings,
seeded-user logins and profiles, role restrictions, and admin device writes.
The existing local database remained at 17 devices, 3 alerts and 0 users:
the real seed stopped before writes because both demo password settings were
missing. Real-account login, role controls and authenticated screenshots remain
pending until the learner configures the local passwords and runs the seed.

| Area | Classification | Evidence and limitations |
| --- | --- | --- |
| Authentication | **Already protected** | [auth.py](fastapiCapstone-/app/auth.py) requires a valid signed, unexpired HS256 token and an active current database user on protected routes. [security.py](fastapiCapstone-/app/security.py) uses Argon2 and a dummy verification for unknown users. No account provisioning or login rate limiting exists; require rate limiting and HTTPS before deployment. |
| Authorization | **Already protected** | Data routes require an active user; device creation and status updates require the current database role `admin`. The simulated probe is read-only. Health, login and local docs remain public. |
| Validation | **Already protected** | [models.py](fastapiCapstone-/app/models.py) enforces bounded device IDs and names, enum values and IPv4; [devices.py](fastapiCapstone-/app/routes/devices.py) bounds search and pagination. Login inputs have bounds. Further domain rules and deployment resource limits require review. |
| SQL queries | **Already protected** | Inspected repositories and user lookup use SQLAlchemy expressions and bound values rather than interpolating user input. This describes inspected paths, not future code. |
| XSS | **Already protected** | [App.tsx](frontend/src/App.tsx) and [Analytics.tsx](frontend/src/Analytics.tsx) render data as React text; no raw HTML rendering was found. This is not a full browser or deployment audit. |
| Error handling | **Requires review** | Authentication failures are generic; validation responses do not echo input. Existing 404/409 handlers and transaction rollback remain. Review production server/debug configuration and unexpected failures, including concurrent registration errors. |
| Secrets | **Requires review** | [config.py](fastapiCapstone-/app/config.py) generates a random local secret if absent, or uses an environment-provided secret. `.env` is ignored. Deployment secret storage, permissions of pre-existing `.env` files, rotation, backups and database access require review. No hardcoded signing fallback exists. |
| Logging | **Requires review** | [logging_config.py](fastapiCapstone-/app/logging_config.py) redacts selected top-level keys, including password hashes and access tokens. Nested fields, differently named keys, request paths and other logging sources are not covered. Avoid logging credentials or complete bodies. |
| CORS | **Already protected** | Explicit configured origins, methods and headers are allowed; the defaults are the two local Vite origins. CORS is a browser policy, not authentication. Production origins and proxy configuration require review. |

The optional local demo-user seed creates accounts only when explicitly run;
the seed skips existing usernames without changing them. Demo passwords are
read from the ignored local `.env`, which requires filesystem protection and
must never be used as a production secret store.
The local `.env` is ignored and not tracked by Git. Both local frontend
origins passed CORS preflight against port 8001. SQL parameterization, React
text rendering, response headers, validation, token rejection, inactive and
deleted users, and top-level log redaction were reviewed or exercised by the
isolated test suite; these checks do not constitute a full security audit.
The React frontend authenticates via the same-origin `/api` proxy and retains
the token and profile only in memory. It hides write controls from viewers,
but the backend remains the authorization boundary. Logging out aborts
in-flight requests and unmounts dashboard state. JWTs are bearer credentials: use TLS, protect tokens
and signing keys, and apply login rate limiting and appropriate deployment
controls. Local development uses HTTP. There is no MFA, refresh-token mechanism,
per-token revocation, password reset, or production login rate limiting.
This assessment does not establish that other code or deployments are secure.
