#!/bin/bash
# Starts the API, the web app and the proxy. If one of them stops, the container stops so it gets restarted.
set -eu
mkdir -p /data/uploads

# secrets are made on the first start and kept on the disk, so none have to be typed into a dashboard
if [ ! -s /data/secrets.env ]; then
  (umask 077; python -c "import secrets; print(f'JWT_SECRET={secrets.token_hex(32)}\nBOT_SECRET={secrets.token_hex(32)}')" > /data/secrets.env)
fi
while IFS='=' read -r name value; do
  [ -n "${!name:-}" ] || export "$name=$value"
done < /data/secrets.env

cd /app/api
python -c "from app.migrate import migrate; migrate()"
if [ "${SEED_DEMO:-false}" = "true" ]; then python -m scripts.seed_demo; fi

uvicorn app.main:app --host 127.0.0.1 --port 8000 &
(cd /app/web && HOSTNAME=127.0.0.1 PORT=3000 exec node server.js) &
caddy run --config /app/single/Caddyfile --adapter caddyfile &

# The Bale bot runs only when a token is set. It restarts by itself, so trouble with Bale never takes the site down.
if [ -n "${BALE_BOT_TOKEN:-}" ]; then
  (while true; do python -u /app/bot/bot.py || true; sleep 30; done) &
fi

wait -n
echo "a part of the app stopped; restarting" >&2
exit 1
