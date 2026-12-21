# Provisional REST API

Swagger at /docs and JSON schema at /openapi.json provide request and response definitions. GET /health checks process liveness. All paths below start with /api. Company context is server-side. Use JSON. Successful reads and updates return 200, creates 201 and deletes 204. Errors use detail with a message or validation list. Expect 403 for disabled development context, 404 for missing tenant records, 409 for conflicts, 422 for invalid input and 503 for database availability errors.

| Path | Methods and payload |
|---|---|
| /resources | GET development resource-to-operation map |
| /permissions/validate | POST permission map for supported operation validation |
| /groups | GET list or POST name and permissions |
| /groups/{id} | GET, PUT name and permissions, DELETE |
| /groups/{id}/members | GET employees |
| /groups/{id}/permissions | GET or PUT permission map |
| /employees | GET employees with groups, restrictions and effective access |
| /employees/{id} | GET, PUT name, email and status (active or inactive), DELETE |
| /employees/{id}/groups | PUT array of group IDs to replace memberships |
| /employees/{id}/permissions | GET employee including effective access, PUT object with required restrictions key |
| /invitations | GET history or POST email and groups array |
| /invitations/{id} | GET or PATCH with status cancelled |
| /invitations/{id}/mock-accept | POST name to create an active employee in development |
| /settings | GET or PUT name, email, address, description, logo and date_format (ISO, UK or US) |
| /dashboard | GET company settings and counts |

Example group body

```json
{"name":"Dispatch","permissions":{"orders":["view","update"]}}
```

An employee inherits the union of current group grants with {"restrictions":null}. Use {"restrictions":{}} to deny all or {"restrictions":{"orders":["view"]}} for a subset. The server validates subsets on write and intersects on every read. Stored restrictions can become applicable again when a grant returns. Status is separate from permission calculation. No customer API enforcement is performed.

Only pending invitations can be cancelled or mock accepted. Expiry after seven days is evaluated when accessing invitations or the dashboard. Lists are unpaginated. The frontend filters locally.
TiDB environments require POST /api/auth/login with username and password. Use the returned token as Authorization Bearer on all administrative requests. POST /api/auth/logout revokes it. Mock acceptance is available only in the disposable SQLite demo.
