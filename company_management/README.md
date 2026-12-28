# Company management

## Local Business Operations integration

Run the API integration service on port 8000. Velora uses port 8001 and Company Management uses 8002. In the ignored `company_management/.env`, set
`CONNECTOR_BASE_URL=http://localhost:8000` and `CONNECTOR_ADMIN_KEY` to its admin key.
Keep the key on the FastAPI server. Use `APP_ENV=development`, `DB_NAME=super_admin_dev`
and allow `http://127.0.0.1:5173` in `CORS_ORIGINS`. Restart FastAPI after changes.

Run these commands in separate terminals from the repository root after installing the backend requirements.

```powershell
.\.venv\Scripts\python.exe -m uvicorn company_management.main:app --host 127.0.0.1 --port 8002
.\.venv\Scripts\python.exe -m http.server 5173 --bind 127.0.0.1 --directory public-web
```

Open [the static workspace](http://127.0.0.1:5173/). The authenticated company ID must
match the integration application ID. Provision the owner and company settings under
that same ID. Registering another company creates a different ID.

The Groups editor reads `companies.approved_operations`, for example
`{"orders":["GET /api/v1.2/orders/{id}"]}`. Missing catalogs grant no operations.
Unrestricted employees inherit the approved union of their groups. Explicit
restrictions narrow it and an empty selection grants nothing.

Business Operations uses the approved endpoint list and rechecks permissions on
execution. Supply JSON objects for path and query parameters and JSON or `null` for
the body. An execution can change real customer data. After a timeout, check the
customer system before trying again. Hosted deployments require a reachable HTTPS
connector URL because localhost refers to the FastAPI host.

The following instructions cover the legacy standalone React frontend.

## Windows PowerShell

Use Python 3.12 and Node 22.12+ or 24 LTS. See [production prerequisites](DEPLOYMENT.md) before publishing. From the extracted root run

```powershell
py -3.12 -m venv company_management\.venv
.\company_management\.venv\Scripts\python.exe -m pip install -r company_management\requirements.txt
if (!(Test-Path company_management\.env)) { Copy-Item company_management\.env.example company_management\.env }
notepad company_management\.env
```

Only copy the example on first setup. Complete [database setup](DATABASE_DOCUMENTATION.md) before starting. Run from the same root

```powershell
.\company_management\.venv\Scripts\python.exe -m uvicorn company_management.main:app --host 127.0.0.1 --port 8000
```

In a second terminal from the extracted root

```powershell
Set-Location src\company-management
npm.cmd ci
$env:VITE_API_BASE_URL = 'http://localhost:8000/api'
npm.cmd run dev -- --host localhost --port 5173 --strictPort
```

Open http://localhost:5173 and http://localhost:8000/docs. If localhost resolves only to IPv6, set VITE_API_BASE_URL to http://127.0.0.1:8000/api and restart Vite. Create a group, grant operations, invite an email and choose Mock accept. Open Employees → Manage to set restrictions. Save one section at a time.

## Optional disposable demo

After installing dependencies, use these alternative commands from the root in two separate PowerShell windows. Data is stored in memory and lost on backend restart. Use a single worker.

```powershell
$env:APP_ENV='development'
$env:CORS_ORIGINS='http://127.0.0.1:5173'
.\company_management\.venv\Scripts\python.exe -m uvicorn company_management.local_demo:app --host 127.0.0.1 --port 8000
```

```powershell
Set-Location src\company-management
$env:VITE_API_BASE_URL='http://127.0.0.1:8000/api'
$env:VITE_LOCAL_DEMO='true'
npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Open http://127.0.0.1:5173. To switch to TiDB, stop both servers and follow the main instructions in fresh terminals.

## Integration handoff

Mount the default export of src/company-management/CompanyManagement.jsx under the existing React Router. The standalone main.jsx supplies a HashRouter only for development. Reserve companyTab and record query parameters. Override --color-primary, --color-surface, --color-border, --color-background and --color-text in the host theme. Include main.api under the host FastAPI app without adding a second /api prefix. Replace the development_owner dependency in transaction with a verified owner context. Remove the mock acceptance route before deployment. Configure host CORS separately.

Review dependencies before merging. React, React DOM, React Router and Vite support the independent harness. FastAPI, Pydantic with email validation, PyMySQL, Uvicorn and python-dotenv supply the API, configuration and driver. httpx supports tests. No root entry points need changes for standalone use.

See [API](API_DOCUMENTATION.md), [tests](TESTING.md), [progress](PROGRESS.md) and [limitations](KNOWN_ISSUES.md).
See [restricted hosting and GitHub instructions](DEPLOYMENT.md). Use one worker. Sessions expire after 30 minutes or on restart.
