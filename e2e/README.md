# End-to-end checks

These checks drive the real Next.js frontend in headless Chrome and call the real FastAPI backend. Together they cover:

- login and logout, plus the session cookie flags;
- protected routes and expired sessions;
- the dashboard;
- customer, product and order CRUD;
- role-based access for every role;
- navigation, the 404 page and phone-width layout.

They have no npm or pip dependencies beyond the backend's virtual environment. They need Node.js 22 or later, for the global `fetch` and `WebSocket`, and a local Chrome.

## Safety

- Everything runs against a **separate database**, `nexasales_e2e_test` by default.
- `e2e_db.py` refuses to start unless the name ends in `_test` and differs from the application database in `backend/.env`. Your real data is never read or modified.
- `backend.py --reset` empties only the E2E database's business tables.
- The backend's pytest suite uses its own `nexasales_test` database (see `backend/tests/conftest.py`). Do not point the two at the same database: pytest truncates all users before each test.
- Test users get random passwords. These are written to the git-ignored `e2e/users.json` and are never printed.

## One-time setup

Run from the repository root:

```powershell
backend\venv\Scripts\python.exe e2e\create_db.py       # create + migrate nexasales_e2e_test
backend\venv\Scripts\python.exe e2e\backend.py --serve  # API on :8001 (leave running)
backend\venv\Scripts\python.exe e2e\users.py            # in a second terminal: one user per role
```

## Run

Start the frontend against the E2E API on port 3001:

```powershell
cd frontend
$env:NEXT_PUBLIC_API_URL = "http://127.0.0.1:8001/api/v1"
npx next dev -p 3001 -H 127.0.0.1
```

Then run the suites from the repository root:

```powershell
powershell -ExecutionPolicy Bypass -File e2e\run_all.ps1
```

Each suite prints `[PASS]`/`[FAIL]` lines and a summary, and exits non-zero on failure. Run a single suite with `node e2e\check_orders.mjs` or `backend\venv\Scripts\python.exe e2e\check_auth.py`.

Optional environment variables:

| Variable | Default |
|---|---|
| `CHROME_PATH` | `C:\Program Files\Google\Chrome\Application\chrome.exe` |
| `E2E_FRONTEND_URL` | `http://127.0.0.1:3001` |
| `E2E_API_URL` | `http://127.0.0.1:8001/api/v1` |
| `E2E_DB_NAME` | `nexasales_e2e_test` |

The suites create their own records with unique codes, and most delete them afterwards. The dashboard suite leaves its seeded orders in place, so totals accumulate across runs. Use `backend.py --reset` to start clean.

The insights suite first runs `seed_history.py`, which writes 140 days of dated orders for six `E2E-HIST-` customers straight into the E2E database (the order API always stamps the current time, and the forecasting, churn and anomaly models need history). When that history already exists, it only shifts it by whole days so the newest order is yesterday again; the seeded pattern stays relative to today.

The security suite (`check_security.mjs`) locks a random, unregistered email to test sign-in throttling. It never locks an E2E account.

## Cleanup

Stop the two servers. To remove everything, drop the E2E database:

```sql
DROP DATABASE nexasales_e2e_test;
```
