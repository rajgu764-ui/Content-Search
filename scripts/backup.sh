#!/usr/bin/env bash
# MongoDB backup script: daily/weekly/monthly rotation.
# Usage: ./scripts/backup.sh [daily|weekly|monthly]
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-/backups}"
MONGODB_URI="${MONGODB_URI:-mongodb://mongo:27017}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-30}"
MODE="${1:-daily}"
TIMESTAMP="$(date +%F_%H%M)"

mkdir -p "${BACKUP_DIR}/${MODE}"

mongodump \
  --uri="${MONGODB_URI}" \
  --gzip \
  --archive="${BACKUP_DIR}/${MODE}/backup_${MODE}_${TIMESTAMP}.gz"

echo "Backup complete: ${BACKUP_DIR}/${MODE}/backup_${MODE}_${TIMESTAMP}.gz"

# Retention cleanup
find "${BACKUP_DIR}/${MODE}" -name '*.gz' -mtime +"${RETENTION_DAYS}" -delete
echo "Cleaned backups older than ${RETENTION_DAYS} days."
