# Production release checklist

The GitHub baseline is 420805f. This local candidate must stay off the auto-deploy branch until the project lead approves release and the following dependencies are complete.

- Obtain the authentication contract, tenant and owner claims, approved password and session policy, email provider, invitation lifecycle, monitoring and audit integration. Test two real isolated test companies. The existing single administrator is only suitable for controlled development. Rotate the previously exposed administrator password through an authorized operator before broader use and invalidate existing sessions by restarting the service.
- Obtain an approved production database name and account from the database owner. Never point this candidate at the current development deployment. It will reject the development database in production. Keep the existing account and data separate.
- Confirm hosting plan suitability and branch or pull request policy. A push to main can deploy both services automatically.

## Database preparation

Use a separate pre-created, empty TiDB database. Set environment variables in an approved secret manager. Do not copy development .env files onto the hosting service.

| Name | Production setting |
|---|---|
| APP_ENV | production |
| DB_HOST | Approved cluster DNS hostname |
| DB_PORT | 4000 or connection panel value |
| DB_NAME and APPROVED_PRODUCTION_DB | Exact same approved name, distinct from super_admin_dev |
| DB_USER and DB_PASSWORD | Dedicated restricted application credentials |
| DB_SSL_CA | certs/isrgrootx1.pem for the verified current issuer |
| DB_SSL_VERIFY | true |
| CORS_ORIGINS | https://super-admin-three-omega.vercel.app |

A matching name is a configuration check. It cannot prove approval or database privileges. Confirm grants with the database owner. The application account needs SELECT, INSERT, UPDATE and DELETE only on the approved management tables and only necessary read access to approved identity tables. Do not grant schema creation, account management or global privileges. Use a separate time-limited migration account with CREATE and INDEX privileges. In Render's service Connect panel, obtain the actual [outbound ranges](https://render.com/docs/outbound-ip-addresses). Restrict the [TiDB public endpoint firewall](https://docs.pingcap.com/tidbcloud/configure-serverless-firewall-rules-for-public-endpoints/) to authorized egress and operator addresses. Vercel does not access TiDB directly.

From the repository root using the project Python environment, review the management-only DDL first. Only after approval and backup run the apply command in the migration environment.

```powershell
python -m company_management.migrate
python -m company_management.migrate --apply $env:APPROVED_PRODUCTION_DB
python -m company_management.tidb_setup
```

The baseline creates missing tables and indexes only. It excludes the demo seed, database creation, identity provisioning and all other team schemas. It refuses unfamiliar tables. It does not reconcile incompatible existing definitions. Compare SHOW CREATE TABLE and SHOW INDEX against the dry run. DDL can commit partially. Inspect before retrying. Do not use --init or seed.sql in production. Coordinate identity schema separately before enabling traffic.

## Backup and recovery

1. Agree on required recovery point and time objectives. Confirm retention and restore support for the selected TiDB plan. Before changes, verify a restorable backup and record its ID, schema revision and time. If managed snapshots are unavailable, arrange an approved encrypted logical export of schema and data. Keep backups outside Git with access controls and tested retention.
2. Restore into a new isolated database using [TiDB recovery guidance](https://docs.pingcap.com/tidbcloud/backup-and-restore/). Verify table definitions, row counts per tenant, group relationships, restrictions, owner access and isolation using authorized test identities. Record actual recovery times. No restore drill has been performed in this workspace.
3. During rollback pause writes, reconcile changes since the restore point and get operator approval before switching the runtime credentials and approved database name together. Restart to revoke sessions. Verify readiness and tenant separation before reopening traffic. Preserve the original database.

## Release after approval

Run the checks in TESTING.md. Review git status, diff and secret scan. Confirm origin is https://github.com/NAVEEN-27092006/super_admin and confirm branch policy. Create a feature branch if required. Stage only reviewed files under company_management and src/company-management. Review git diff --cached and git diff --cached --check before committing. Push without force and verify git rev-parse HEAD against git ls-remote origin for that branch. Obtain required PR reviews before merge.

- Render uses repository root, Python 3.12, build `pip install -r company_management/requirements.txt` and start `uvicorn company_management.main:app --host 0.0.0.0 --port $PORT --no-proxy-headers`. Configure the variables above and verified HTTPS ingress at the edge. Keep one worker until shared sessions and throttling are approved. Verify actual dashboard settings separately from render.yaml.
- Vercel root is src/company-management. Use Vite, Node 24.x, npm ci, npm run build and dist. Set VITE_API_BASE_URL=https://super-admin-dlu4.onrender.com/api and leave VITE_LOCAL_DEMO unset. Never put secrets in VITE_ variables. The CSP permits the current API host. Review both the policy and CORS for any domain change.
- Verify [health](https://super-admin-dlu4.onrender.com/health), anonymous 401 on /api/dashboard, preflight with Authorization, authenticated /api/ready and logout revocation. Health only verifies process liveness. Exercise both tenants from the [frontend](https://super-admin-three-omega.vercel.app) before accepting release.

## Availability limits

Verify actual plans and current usage in each provider dashboard. No uptime guarantee is assumed.

- [Render Free](https://render.com/docs/free) can sleep after 15 idle minutes. The workspace shares 750 monthly free instance hours. Cold starts can delay requests and process restarts invalidate in-memory sessions.
- [Vercel Hobby](https://vercel.com/docs/plans/hobby) includes 1 million CDN requests and 100 GB fast data transfer monthly. [Vercel terms](https://vercel.com/legal/terms) restrict Hobby use to personal or non-commercial projects. Obtain plan approval before commercial use.
- Eligible [TiDB Cloud MySQL Starter](https://docs.pingcap.com/tidbcloud/select-cluster-tier/) instances include 5 GiB row storage, 5 GiB columnar storage and 50 million request units monthly. Units are database work, not HTTP requests. Quota exhaustion can block new connections. Monitor usage and set alerts. No upgrades or paid services were authorized.
