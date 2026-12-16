#!/bin/bash
# Build the web app here, then upload it with the API to a Liara Docker app.
#   infra/single/deploy-liara.sh APP_NAME [--team-id ID]
# Only committed API files are uploaded, so .env files and databases stay on this computer.
set -euo pipefail
app=${1:?usage: deploy-liara.sh APP_NAME [liara options]}; shift
root=$(cd "$(dirname "$0")/../.." && pwd)
out=$(mktemp -d); trap 'rm -rf "$out"' EXIT

(cd "$root/web" && npm ci --silent && rm -rf .next && NEXT_PUBLIC_API_URL=/api npm run build)
pack=$(mktemp -d)
cp -r "$root/web/.next/standalone/." "$pack/"
cp -r "$root/web/.next/static" "$pack/.next/static"
cp -r "$root/web/public" "$pack/public"
rm -f "$pack"/.env*
tar -czf "$out/web.tar.gz" -C "$pack" .
rm -rf "$pack"

git -C "$root" archive HEAD api | tar -x -C "$out"
git -C "$root" archive HEAD bot/bot.py | tar -x -C "$out"
cp -r "$root/infra/single" "$out/single"
cp "$root/infra/single/Dockerfile.prebuilt" "$out/Dockerfile"
cp "$root/liara.json" "$out/"
du -sh "$out"
[ "${BUILD_ONLY:-}" ] && { docker build -t "$app-check" "$out"; exit; }
cd "$out" && liara deploy --app "$app" --platform docker --port 8080 --no-app-logs "$@" < /dev/null
