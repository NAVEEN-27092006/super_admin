# Release checklist

The hosted application requires administrator sign-in. GET /health is public.

## Required before enabling administration

- Run a single Uvicorn worker on one instance. The administrator belongs to ADMIN_COMPANY_ID (default demo). Provision once from a trusted operator workstation using python -m company_management.provision with a high entropy password on standard input. Never include the password in source, command arguments or Vite variables. The command creates the separate administrator table and refuses to replace an owner. Keep APP_ENV=production. Mock acceptance is SQLite-only.
- Obtain lead approval for SQL and the shared resource contract. This implementation targets super_admin_dev only. Before real company data, provision a separate approved production database and migrate the hard-coded development database checks and schema with review. Do not run seed or initialization scripts during deployment.
- Confirm a protected preview or approved domain and the actual Render egress IP ranges. Keep the frontend private until access control is integrated.

## GitHub after approval

For a new empty private repository only, create it without starter files. Run in the project root in PowerShell after replacing OWNER and REPO. For an existing team repository, clone it separately, inspect its history, create a feature branch from the team's default branch and copy only the reviewed module files. Do not initialize over the team repository or force-push.

```powershell
git init -b main
git check-ignore -v company_management/.env company_management/.deps/ company_management/.venv/ src/company-management/node_modules/ src/company-management/dist/
git add -- company_management src/company-management
git diff --cached --name-only
git diff --cached --check
git status --short
```

Review the list. Only .env.example files and the public ISRG certificate belong in Git. Stop if local secrets or build artifacts appear. After approval for the push, run

```powershell
git commit -m "Prepare company management and restricted hosting configuration"
git remote add origin https://github.com/OWNER/REPO.git
git push -u origin main
```

## Render after deployment approval

1. Create a Web Service from the private repository. Use Python 3, branch main, repository root (leave Root Directory blank). Set auto-deploy off. The equivalent Blueprint is company_management/render.yaml. Review plan and region before creating a service.
2. Build with `pip install -r company_management/requirements.txt`. Start with `uvicorn company_management.main:app --host 0.0.0.0 --port $PORT --no-proxy-headers`. Set health check path to /health.
3. Set APP_ENV=production. Set CORS_ORIGINS to the exact approved HTTPS frontend origin, with no trailing slash, path or wildcard. Separate additional approved origins with commas. If the final origin is unknown, use https://pending.invalid until assigned.
4. For the development database verification only, set DB_HOST to the public DNS hostname in the TiDB Connect panel, DB_PORT=4000, DB_NAME=super_admin_dev, DB_SSL_CA=certs/isrgrootx1.pem and DB_SSL_VERIFY=true. Enter the full DB_USER and DB_PASSWORD through Render's secret environment fields. Use a database-scoped account and keep secrets out of Git, logs and Vercel. The read-only setup check needs SELECT on the development tables.
5. Under Render service Connect → Outbound, obtain the actual region-specific IP ranges. In TiDB Cloud public endpoint firewall settings allow the required outbound ranges or dedicated egress addresses only. Keep TCP 4000 reachable from Render. Avoid opening access to all IPs. Vercel and browsers do not connect to TiDB.
6. In a Render shell or private job with the same environment and network run `python -m company_management.tidb_setup` without --init. Require verified TLS, nine tables and demo settings. /health is process liveness only. Local success cannot verify Render networking.
7. Verify GET /health returns 200, anonymous /api/dashboard returns 401, and /docs and /openapi.json return 404. Test login, dashboard and logout.

## Vercel after deployment approval

Import the same repository. Set Root Directory to src/company-management, framework Vite, Node 22.x, install command `npm ci`, build command `npm run build`, output dist. The included vercel.json supplies the build settings. HashRouter does not require a route rewrite. Set VITE_API_BASE_URL to the actual HTTPS Render URL ending in /api for each approved environment, for example https://YOUR-SERVICE.onrender.com/api. Leave VITE_LOCAL_DEMO unset. Never put credentials in VITE_ variables. Restrict deployment access, then build. Update Render CORS_ORIGINS with the assigned Vercel origin and restart Render. Rebuild Vercel whenever the API URL changes. Review automatic Git deployment settings before subsequent pushes.

## Checks from the project root

```powershell
.\company_management\.venv\Scripts\python.exe -m unittest company_management.test_api company_management.test_tidb company_management.test_hosting -v
Set-Location src/company-management
npm.cmd ci
node test.mjs
# With the local development API running on 127.0.0.1:8000
node test.mjs --live
$env:VITE_API_BASE_URL='https://YOUR-SERVICE.onrender.com/api'
npm.cmd run build
```

References: [Vercel Vite](https://vercel.com/docs/frameworks/frontend/vite), [Render FastAPI](https://render.com/docs/deploy-fastapi), [Render Blueprint](https://render.com/docs/blueprint-spec), [Render outbound addresses](https://render.com/docs/outbound-ip-addresses), [TiDB public firewall](https://docs.pingcap.com/tidbcloud/configure-serverless-firewall-rules-for-public-endpoints/).
