# Release blockers

- The live deployment is the previous single-owner build. Sessions and throttling are process-local. No public registration, verification, recovery or tenant selection is implemented. The existing credential appeared in a screenshot and needs authorized rotation.
- The developer configuration currently uses a root-style DB username. Render's actual grants and network allowlist have not been certified. The local candidate fails closed in production without a separate approved database and non-root account.
- Real delivery, secure acceptance, administrative audit logging and security monitoring await the responsible team and project lead. Mock acceptance is SQLite-only. Monitoring, activity, subscriptions and connected apps use labeled samples. resources.json is provisional.
- UI lists load together without pagination. Concurrent edits can replace stale memberships. Historical group links are removed on group deletion. Review scale, backup restoration and write contention before launch.
- Hosted registration and two-company end-to-end tests remain blocked. No paid plan or uptime guarantee has been assumed.
