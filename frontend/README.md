# NetPulse frontend

Start the backend from `../fastapiCapstone-`:

```bash
source .venv/bin/activate
python -m uvicorn app.main:app --reload --port 8001
```

In a second terminal, start the frontend from this directory:

```bash
npm install
npm run dev
```

Open the URL printed by Vite. Its development server proxies `/api` requests to `http://127.0.0.1:8001`. For a deployed production build, configure the hosting server to proxy `/api` to the backend as well.

Sign in with an active backend user. See the backend README for the optional local demo-user seed. The frontend calls `/api/auth/login` and `/api/auth/me`, and holds the token and profile in memory only. Reloading or logging out requires signing in again. Protected requests start only after the profile loads; a 401 returns to sign-in and a 403 displays a permission error. The backend remains responsible for authorization.

Admins can register devices and change their status. Viewers can read inventory and analytics but do not see write controls. The dashboard loads device and alert analytics from `/api/analytics/devices`. The bars show online/offline counts by device type; latest alerts are the latest per existing device. Analytics refreshes after registration, a status change, or when the inventory is refreshed. The backend probe is simulated and read-only.

Development CORS defaults permit `http://localhost:5173` and `http://127.0.0.1:5173`. Other deployments need appropriate backend CORS settings or a same-origin proxy. Only requests to the same-origin `/api` proxy receive the bearer token; redirects are rejected. Use HTTPS in production.

Run `npm run build` to create the production bundle and `npm run lint` to check the source.
