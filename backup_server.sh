#!/bin/sh
# Consistent offline backup of DB, file volume and private configuration.
set -eu
cd "$(dirname "$0")"
umask 077
out="${1:-../unidesk-backups/$(date +%Y%m%d-%H%M%S)}"
mkdir -p "$(dirname "$out")"
mkdir -m 700 "$out"
out=$(cd "$out" && pwd)
test -f .env
cp .env "$out/server.env"
chmod 600 "$out/server.env"
docker compose stop web
trap 'docker compose up -d web >/dev/null 2>&1 || true' EXIT
# Do not pipe through a shell that would hide pg_dump's failure.
docker compose exec -T db pg_dump -U bootstrap -d desk -Fc > "$out/database.dump.tmp"
docker compose run --rm --no-deps -T --entrypoint tar web -C /data -czf - . > "$out/files.tar.gz.tmp"
test -s "$out/database.dump.tmp" && test -s "$out/files.tar.gz.tmp"
gzip -t "$out/files.tar.gz.tmp"
mv "$out/database.dump.tmp" "$out/database.dump"
mv "$out/files.tar.gz.tmp" "$out/files.tar.gz"
(cd "$out" && sha256sum database.dump files.tar.gz server.env > SHA256SUMS)
printf 'Backup saved privately: %s\n' "$out"
