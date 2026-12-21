# Limitations

- Live schema, verified TLS, seed persistence and rollback passed. Concurrent write contention remains untested. SQL adoption requires lead approval.
- One administrator per deployment with in-memory sessions. No email delivery, secure invite links, billing or security monitoring. External apps, subscription and activity are labeled samples.
- resources.json and REST contracts are provisional. Reconcile IDs and migrate development grants before replacing the fixture.
- The standalone harness loads all lists together and serializes company transactions. Large tenants will need paging and concurrency review. Concurrent full-form saves can overwrite stale edits. Save one section at a time. Refresh after a network failure before retrying a write.
- Historical invitation group links disappear when those groups are deleted. Dates use UTC. Small-screen layout still needs verification.
