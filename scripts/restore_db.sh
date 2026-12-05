#!/usr/bin/env bash
set -euo pipefail
if [ $# -ne 1 ]; then
  echo "Usage: scripts/restore_db.sh backups/file.dump" >&2
  exit 1
fi
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
docker compose exec -T db pg_restore -U "${POSTGRES_USER:-swiftdeliver}" -d "${POSTGRES_DB:-swiftdeliver}" --clean --if-exists < "$1"
echo "Restored $1"
