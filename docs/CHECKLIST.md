# SwiftDeliver checklist

## Completed

- Docker Compose for development and production, Nginx, PostGIS, health checks, and non-root production API user
- PostgreSQL/PostGIS schema, constraints, spatial indexes, and Alembic migration
- Argon2id passwords, short-lived access JWT, rotating refresh cookie, CSRF on cookie mutations, login rate limit
- Backend role checks and agent order isolation
- Order create, edit, assign, cancel, status machine, history, CSV export, phone normalization, coordinate paste, pin storage
- Manual call log and a disabled webhook until `CALL_WEBHOOK_SECRET` is set
- Dashboard KPIs, charts, agent leaderboard, and customer leaderboard from the API
- Monthly delivery map with filters, clustering, optional heatmap, legend, fit, and fullscreen
- Orders of the day with map, table, filters, sorting, pagination, and create/edit
- Agent directory, approval, activation, password reset, profile, calendar, and salary history
- Income calendar and salary outcome with partial payments, idempotency, and separate USD/LBP totals
- WebSocket ticket channel, notification center, agent offline queue, and logout cache clearing
- PWA manifest and service worker that precaches the shell and does not cache map tiles
- English and Arabic with document-level RTL
- Development seed and administrator bootstrap
- Backend pytest and frontend vitest
- Backup and restore scripts, production notes, and starter Kubernetes manifests

## Not automatic

- Incoming telephone detection. Calls are logged by hand until a provider is configured.
- Satellite tiles and route duration. Both stay unavailable until a provider URL is configured.
- Background GPS tracking. Location is sent only when an agent allows it on one status update.
- Production demo data. The seed command exits unless `ENVIRONMENT=development`.
