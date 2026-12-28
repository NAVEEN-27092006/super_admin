# Super Admin

Super Admin lets company administrators invite employees, organize groups, assign permissions and review activity. The [React frontend](src/company-management/) uses Vite and Lucide. The [FastAPI backend](company_management/) connects to TiDB Cloud through PyMySQL over verified TLS.

[Open the dashboard](https://super-admin-three-omega.vercel.app) · [Backend health](https://super-admin-dlu4.onrender.com/health)

## Using the dashboard

Create an account for your company and sign in. Create a group, grant its operations and invite employees. An active employee can perform an approved operation only when both their individual permissions and at least one assigned group allow it. Owners have all approved operations.

Use Monitoring to filter audit events. In Company Settings, choose Slate, Midnight, Emerald or Sunset. The browser remembers the theme locally for each company.

## Local setup on Windows

Use Python 3.12, Node.js 22.12 or newer, and an approved TiDB development database named `super_admin_dev`. Run PowerShell from the repository root.

### 1. Configure the backend

```powershell
py -3.12 -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r company_management/requirements.txt
if (!(Test-Path company_management/.env)) {
    Copy-Item company_management/.env.example company_management/.env
}
notepad company_management/.env
```

Set `DB_HOST`, `DB_PORT`, `DB_USER` and `DB_PASSWORD` using your TiDB connection details. Allow your development IP in TiDB Cloud. Keep `APP_ENV=development`, `DB_SSL_VERIFY=true` and `DB_SSL_CA=certs/isrgrootx1.pem`. Configure the SMTP fields in the [environment template](company_management/.env.example) for invitation and password reset emails.

### 2. Review the schema and start FastAPI

The first command prints the migration plan. Run the second only when authorized to apply it to the development database. The server does not migrate tables on startup.

```powershell
& $python -m company_management.migrate
& $python -m company_management.migrate --dev --apply super_admin_dev
& $python -m uvicorn company_management.main:app --host 127.0.0.1 --port 8000
```

Check [local health](http://127.0.0.1:8000/health). This confirms the API process is running. An authenticated owner can check database connectivity through `GET /api/ready`.

### 3. Start React

Open a second PowerShell window at the repository root.

```powershell
Set-Location src/company-management
npm.cmd ci
$env:VITE_API_BASE_URL = "http://127.0.0.1:8000/api"
npm.cmd run dev -- --host localhost --port 5173 --strictPort
```

Open [localhost:5173](http://localhost:5173).

## Tests and production build

Run from the repository root after installing both sets of dependencies.

```powershell
.\.venv\Scripts\python.exe -m unittest company_management.test_api company_management.test_tidb company_management.test_hosting -v
Set-Location src/company-management
node test.mjs
$env:VITE_API_BASE_URL = "https://super-admin-dlu4.onrender.com/api"
npm.cmd run build
```

## Deployment

| Service | Configuration |
| --- | --- |
| Vercel | Root `src/company-management`, build `npm run build`, output `dist`. Set `VITE_API_BASE_URL=https://super-admin-dlu4.onrender.com/api` before building. |
| Render | Set `APP_ENV=production` and use `https://super-admin-three-omega.vercel.app` for both `APP_URL` and `CORS_ORIGINS`. Configure SMTP and database secrets on the server. |
| TiDB Cloud | Use a separate production database with matching `DB_NAME` and `APPROVED_PRODUCTION_DB`. Restrict network access to approved outbound addresses and use a non-root runtime account with limited privileges. |

Keep credentials, tokens and local environment files out of Git. Values prefixed with `VITE_` are visible in the browser. Review the [deployment guide](company_management/DEPLOYMENT.md) before publishing.
