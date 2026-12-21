# Verification

Run from the extracted root after setup. The backend suite needs no credentials.

```powershell
.\company_management\.venv\Scripts\python.exe -m unittest company_management.test_api -v
Set-Location src\company-management
node test.mjs
npm.cmd run build
```

Passed locally with isolated dependencies and Node 18.20.8

- Four FastAPI TestClient scenarios using SQLite in memory with foreign keys and adapted schema syntax. Covers group create, edit, membership and delete, employee details, changes and removal, multi-group union, grant changes, explicit empty and inherited access, excessive grants, invalid resources and operations, tenant isolation, duplicate invitations, cancellation, mock acceptance, expiry, dashboard, settings, validation and simulated connection failure.
- Vite server rendering checks for dynamic operations, individual maxima, loading and error feedback plus simulated network and API failures.
- Production Vite build.

The test run emitted deprecation warnings for TestClient's httpx integration and SQLite datetime adaptation. No failed assertions. Live TiDB checks passed.

Browser smoke tests passed against local_demo. Verified dashboard counts, Dispatch group creation, dynamic order permissions, invitation creation and mock acceptance, employee deactivation and reactivation, view-only restrictions, combined monitoring filters and settings after reload. Native prompts were suppressed in the browser. Replaced them with in-page dialogs and verified acceptance and deactivation.

## Pending smoke checks

On an approved development database, verify the seeded dashboard. Create a uniquely named group, invite a test address, mock accept and refresh after changing access. Restart the API and confirm persistence. Try a duplicate invitation from two tabs and check only one succeeds. Check keyboard navigation, small screens, monitoring filters and a stopped API. Verify TLS and transaction behavior on the target cluster.
Run python -m unittest company_management.test_tidb for offline CA fingerprint, TLS enforcement, placeholder and schema checks.

Live verification passed on super_admin_dev. Run python -m company_management.tidb_setup for a read-only check or python -m company_management.tidb_smoke for transactional test writes under a random company followed by rollback. All six API reads passed with the Vite origin. Earlier browser smoke tests used SQLite.
