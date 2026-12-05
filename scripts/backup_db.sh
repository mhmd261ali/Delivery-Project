#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
mkdir -p backups
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
docker compose exec -T db pg_dump -U "${POSTGRES_USER:-swiftdeliver}" -d "${POSTGRES_DB:-swiftdeliver}" -Fc > "backups/swiftdeliver-${STAMP}.dump"
echo "Wrote backups/swiftdeliver-${STAMP}.dump"
