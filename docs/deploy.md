# Deploying on a server (not yet done)

Needs: a Linux server with Docker (an Iranian provider keeps it reachable during restrictions), two DNS names
pointing at it (app and API), and ports 80 and 443 open.

1. Copy the repository to the server.
2. `cp .env.example .env` and fill it. Generate each secret with `openssl rand -hex 32`. Keep `DEV_MODE=false`.
3. `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build`
4. Open `https://<WEB_DOMAIN>` and sign in with a number listed in `ADMIN_PHONES`.

## Before real students
- **SMS:** no provider is connected. Login codes only appear in `docker compose logs api`, so students
  can't sign in by themselves. Connect one in `send_sms` (`api/app/routers/auth.py`).
- **Permission** to use the past papers and any textbook.
- Check that the server can reach the model provider and Bale.

## Running it
- Database changes are applied when the API starts (`api/migrations`). Take a backup before upgrading.
- Daily dumps are written to `infra/backups/`; copy them somewhere else. Restore with
  `gunzip -c FILE | docker compose exec -T db psql -U nouramooz nouramooz`
- Uploaded files are in the `uploads` volume; back it up too.
