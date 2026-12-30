#!/usr/bin/env bash
# Devolve um backup para um banco vazio.
# Uso: DATABASE_URL=... BACKUP_PASSPHRASE=... scripts/restore.sh <arquivo.dump.gpg>
set -euo pipefail
: "${DATABASE_URL:?informe DATABASE_URL}"
: "${BACKUP_PASSPHRASE:?informe BACKUP_PASSPHRASE}"
file="${1:?informe o arquivo}"
image="${POSTGRES_IMAGE:-postgres:18-alpine}"
export TARGET_URL="${DATABASE_URL/+asyncpg/}"

client() { docker run --rm -i -e TARGET_URL -e PGSSLROOTCERT=/etc/ssl/cert.pem ${BACKUP_NETWORK:+--network "$BACKUP_NETWORK"} "$image" sh -c "$1"; }

tables="$(client 'psql -Atc "select count(*) from pg_tables where schemaname = '"'public'"'" "$TARGET_URL"')"
[ "$tables" = 0 ] || { echo "o banco de destino não está vazio; nada foi alterado" >&2; exit 1; }
gpg --batch --quiet --decrypt --pinentry-mode loopback \
  --passphrase-file <(printf '%s' "$BACKUP_PASSPHRASE") "$file" |
  client 'pg_restore --no-owner --no-acl --exit-on-error --single-transaction -d "$TARGET_URL"'
echo "Backup restaurado"
