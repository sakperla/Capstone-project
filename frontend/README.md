# NetPulse frontend

Start the backend from `../fastapiCapstone-`:

```bash
source .venv/bin/activate
python -m uvicorn app.main:app --reload
```

In a second terminal, start the frontend from this directory:

```bash
npm install
npm run dev
```

Open the URL printed by Vite. Its development server proxies `/api` requests to `http://127.0.0.1:8000`. For a deployed production build, configure the hosting server to proxy `/api` to the backend as well.

The dashboard loads device and alert analytics from `/analytics/devices`. The bars show online/offline counts by device type; latest alerts are the latest per existing device. Analytics refreshes after registration or when the inventory is refreshed.

Run `npm run build` to create the production bundle and `npm run lint` to check the source.
