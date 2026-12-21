# Provisional TiDB development setup

1. Sign in at https://tidbcloud.com/tidbs and select a development cluster. Use Connect to obtain the exact public hostname, port (typically 4000), full username including any required prefix, password and TLS instructions. If network access rules apply, allow your specific client address.
2. The super-admin public endpoint, port 4000, super_admin_dev and certs/isrgrootx1.pem are configured. Set DB_USER and DB_PASSWORD in company_management/.env. Quote special characters. The CA path is relative to the backend. Keep DB_SSL_VERIFY=true. Never commit or send .env.
3. After installing dependencies, use the commands below. Initialization needs CREATE and INDEX privileges. It creates missing objects and seeds missing demo rows. Existing definitions are not migrated. DDL can commit independently. Use a runtime account scoped to this database.
4. Start the API. Invoke-RestMethod http://localhost:8000/api/dashboard should return the seeded company. Use the smoke checks in TESTING.md to verify writes. A 503 warrants checking network access, credentials, certificates and schema.

## Relationships

companies owns one company_settings record and many employees, groups and invitations. Keys pair company_id with UUIDs. employee_groups and invitation_groups join each subject to its groups with composite foreign keys. group_permissions and employee_permission_restrictions store one resource and operation per row. employees.restricted distinguishes inheritance from an empty allowed set. All records have creation and update timestamps. Use a UTC database session default for administrative timestamps. Invitation deadlines and employee joining times are written in UTC.

Employee emails and group names are unique per company. Pending invitations mirror normalized email into pending_email. Terminal states clear that nullable unique key. Membership, status and expiry indexes support lookups. Group deletion removes assignment links including those on historical invitations. Employee removal clears grants and membership links. No business records are stored.

db.py isolates the driver and scoped SQL helpers. The transaction dependency locks the company row before service reads and writes. Related changes commit together. Disconnection rolls back unfinished transactions. Explicit tenant predicates and composite keys protect ownership. The tests adapt the SQL dialect in memory only.

## PowerShell from project root

```powershell
.\company_management\.venv\Scripts\python.exe -m company_management.tidb_setup --init
.\company_management\.venv\Scripts\python.exe -m company_management.tidb_setup
```

The second command is read-only. Stop the temporary SQLite demo before starting company_management.main:app on the same port. Restart after editing .env.
