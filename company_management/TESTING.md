# Verification record

Run from the repository root with the backend environment activated and Node 24.

```powershell
python -m unittest company_management.test_api company_management.test_tidb company_management.test_hosting -v
python -m company_management.migrate
Set-Location src/company-management
npm.cmd ci
npm.cmd audit
node test.mjs
$env:VITE_API_BASE_URL='https://super-admin-dlu4.onrender.com/api'
npm.cmd run build
```

For an authorized development integration check, node test.mjs --live reads the administrator password from standard input. Use a secret manager pipe and verify the target URL before supplying any credentials. Never pass a password as a command line argument.

## Passed

- 17 backend tests. Includes simulated two-company access, same-email invitation isolation, tenant overrides, invalid grants, stale permissions, employee access recalculation, group CRUD, duplicate invites, cancellation, expiry, local mock acceptance, company settings, simulated outage, TLS requirements, production guards, authentication, throttling, expiry, logout, CORS and redacted validation. SQLite compatibility tests exercised baseline migration twice and preserved an existing row.
- Vite production build on Node 24.22.3. The bundler ignored React Router's use-client directive in this client-only SPA. Frontend checks include dynamic grants, offline errors, retry on transient GET failures and no automatic write retries.
- Local SQLite browser navigation across six tabs at 375, 768 and 1366 px without page-level horizontal overflow. No physical device tests.
- Current live baseline returned health 200, dashboard 401 without credentials and preflight 200 for the Vercel origin. The candidate frontend test harness authenticated with the hosted API and separately with the local candidate using development TiDB over verified TLS. It rendered six pages and two permission editors and checked counts. Employee detail used a fixture because the tenant was empty. No hosted data edits were requested.
- Final npm audit reported zero known advisories. Public PyPI release metadata listed no unwithdrawn advisories for 21 locally installed packages. These checks do not guarantee security or describe future dependency resolutions.

## Not verified

No production DB migration, backup restore, registration, duplicate signup, email verification, password recovery, real invitation acceptance, live monitoring or hosted two-company isolation. This candidate was not pushed or deployed.
