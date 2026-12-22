# Progress

## Contract v2 local changes on top of ff5e41f

Run from the repository root with backend dependencies installed. Review SQL with `python -m company_management.migrate`. Back up the target first. For an existing development DB use `python -m company_management.migrate --dev --apply super_admin_dev`. Existing legacy administrators retain username access. Previously implicit employee permissions now grant nothing until explicitly assigned. The migration is additive, with an ID backfill for existing administrators.

Optional development import into an initialized database only: `python -m company_management.seed_v2 ../superadmin_mock_data_v2.json`. Without arguments the loader uses the three sibling starter directories. The JSON bundle also requires the sibling apiEndpoints.json files for approval status. Existing fixture IDs abort the transaction. Seeded employees are business records and have no login credentials.

Use APP_URL plus SMTP_HOST, SMTP_PORT (STARTTLS), SMTP_USER, SMTP_PASSWORD and SMTP_FROM. In development without SMTP, the latest links are in ignored company_management/.deps/mail/*.secret. Open them privately and remove after use. Never commit or share them. Hosted registration requires configured SMTP. Forgot password resends verification for unverified users. Links expire in 24 hours for verification and one hour for reset. Password changes and resets revoke all sessions. Browser requests use first-party HttpOnly cookies through the Vite proxy or Vercel /api rewrite. Keep the rewrite and CSP aligned with the approved host.

All 19 backend tests passed including the corrected Contract v2 fixture, invitation replay, cancellation, expiry and audit isolation. Vite build passed. Reapply the additive migration before using this update. Existing pending invitations have no token and must be cancelled and reissued. POST /api/invitations/accept activates an employee without granting administrator access. GET /api/monitoring supports employee and group IDs, action, status, UTC date, limit and offset. Audit history starts with recorded events. SMTP delivery was mocked in tests. No live migration, hosted cookie validation, merge or deployment performed.

Live baseline and GitHub main verified at 420805f. Candidate branch feature/production-hardening. Both hosts can auto-deploy from main. Do not merge until the production database and identity integration are available.

Completed locally: separate production database guards and management migration, scoped query checks, stale permission suppression, protected readiness, safe validation errors, security headers, bounded read retry, responsive layout and patched React Router 7.18.8 on Node 24. See TESTING.md.

Pending lead decisions: owner registration and session contract, approved email provider, invitation and monitoring integration, production DB and restricted user, Git workflow. Do not deploy the guards to the current super_admin_dev configuration. Rotate the exposed administrator credential with authorization. See DEPLOYMENT.md.
