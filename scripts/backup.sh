#!/usr/bin/env bash
# Cópia criptografada do banco, restaurada em um banco vazio para provar que serve.
# Uso: DATABASE_URL=... BACKUP_PASSPHRASE=... scripts/backup.sh <pasta de saída>
# Não mostra dados nem quantidades: o registro da execução pode ser visto por outras pessoas.
set -euo pipefail
: "${DATABASE_URL:?informe DATABASE_URL}"
: "${BACKUP_PASSPHRASE:?informe BACKUP_PASSPHRASE}"
[ "${#BACKUP_PASSPHRASE}" -ge 20 ] || { echo "BACKUP_PASSPHRASE precisa de pelo menos 20 caracteres" >&2; exit 1; }

out="${1:?informe a pasta de saída}"
image="${POSTGRES_IMAGE:-postgres:18-alpine}"
name="barbearia-backup-$$"
file="$out/barbearia-$(date -u +%Y-%m-%d-%H%M).dump.gpg"
export SOURCE_URL="${DATABASE_URL/+asyncpg/}"
mkdir -p "$out"
umask 077
trap 'docker rm -f "$name" >/dev/null 2>&1 || true' EXIT

# O certificado raiz permite conferir a identidade do banco (sslmode=verify-full).
docker run -d --rm --name "$name" -e POSTGRES_PASSWORD=local -e SOURCE_URL -e PGSSLROOTCERT=/etc/ssl/cert.pem ${BACKUP_NETWORK:+--network "$BACKUP_NETWORK"} "$image" >/dev/null
for _ in $(seq 60); do
  docker exec "$name" pg_isready -q -h 127.0.0.1 && break
  sleep 1
done

echo "Copiando"
docker exec "$name" sh -c 'pg_dump --format=custom --no-owner --no-acl --file=/tmp/copy.dump "$SOURCE_URL"'

echo "Restaurando em um banco vazio"
docker exec "$name" sh -c '
  set -e
  createdb -U postgres prova
  pg_restore -U postgres -d prova --no-owner --no-acl --exit-on-error /tmp/copy.dump
  consulta="select count(*) > 0 from shops"
  [ "$(psql -U postgres -d prova -Atc "$consulta")" = t ] || { echo "a cópia não tem barbearias" >&2; exit 1; }
  versao="select version_num from alembic_version"
  [ "$(psql -U postgres -d prova -Atc "$versao")" = "$(psql -Atc "$versao" "$SOURCE_URL")" ] || {
    echo "a versão da cópia não confere" >&2; exit 1; }
'

echo "Criptografando"
docker exec "$name" cat /tmp/copy.dump |
  gpg --batch --yes --quiet --symmetric --cipher-algo AES256 --pinentry-mode loopback \
    --passphrase-file <(printf '%s' "$BACKUP_PASSPHRASE") --output "$file"
original="$(docker exec "$name" sha256sum /tmp/copy.dump | cut -d' ' -f1)"
decrypted="$(gpg --batch --quiet --decrypt --pinentry-mode loopback \
  --passphrase-file <(printf '%s' "$BACKUP_PASSPHRASE") "$file" | sha256sum | cut -d' ' -f1)"
[ "$original" = "$decrypted" ] || { echo "o arquivo criptografado não confere" >&2; exit 1; }
echo "Pronto: $(basename "$file")"
