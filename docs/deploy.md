# Deploying on a server

The containers have been built and run on a development computer with these files; no server yet.

Needs: a Linux server with Docker (2 CPUs, 4 GB RAM and 40 GB disk are enough; an Iranian provider keeps it
reachable during restrictions), two DNS names
pointing at it (app and API), and ports 80 and 443 open.

1. Copy the repository to the server. If Docker Hub can't be reached from there, set a registry mirror
   your provider offers in `/etc/docker/daemon.json`.
2. `cp .env.example .env` and fill it. Generate each secret with `openssl rand -hex 32`. Keep `DEV_MODE=false`.
3. `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build`
4. Fill the empty database with your question bank (content only, no users). On your computer, take a
   snapshot, copy `content.db` to the server, and load it there:
   ```
   # on your computer
   python3 -c "import sqlite3; sqlite3.connect('api/demo.db').backup(sqlite3.connect('content.db'))"
   # on the server
   docker compose -f docker-compose.yml -f docker-compose.prod.yml cp content.db api:/tmp/content.db
   docker compose -f docker-compose.yml -f docker-compose.prod.yml exec api python -m scripts.copy_content /tmp/content.db
   ```
   `--courses 1,2` copies only those course ids. The file holds question text: delete it afterwards.
5. Open `https://<WEB_DOMAIN>` and sign in with a number listed in `ADMIN_PHONES`. Its code is in
   `docker compose logs api`.

The Bale bot stays off until you have a token; then add `--profile bot` to the command in step 3.

## Before real students
- **SMS:** no provider is connected. With `MOCK_SMS=true` students see their code on the login screen, so
  anyone who knows a student's number can sign in as them. Connect a provider in `send_sms`
  (`api/app/routers/auth.py`) and turn it off.
- **Permission** to use the past papers and any textbook.
- Check that the server can reach the model provider and Bale.

## Running it
- Database changes are applied when the API starts (`api/migrations`). Take a backup before upgrading.
- Daily dumps are written to `infra/backups/`; copy them somewhere else. Restore with
  `gunzip -c FILE | docker compose exec -T db psql -U nouramooz nouramooz`
- Uploaded files are in the `uploads` volume; back it up too.

## Liara (small demo, one app)
Live demo: https://nouramooz.liara.run. One Docker app (512 MB, `small-g2`, `basic` tier) with a 1 GB disk at
`/data` holding the SQLite database, uploads and generated secrets. Only the demo course is loaded.

Redeploy after committing:
```
infra/single/deploy-liara.sh nouramooz --team-id <team id>
```
It builds the web app on your computer, because Liara's builders timed out on the full `Dockerfile`.

Settings (app environment): `DEV_MODE=false`, `MOCK_SMS=true`, `SEED_DEMO=true`, `ADMIN_PHONES`,
`WEB_BASE_URL`, `OCR_ENGINE=tesseract`, `EMBEDDING_MODEL=local`. For the AI features add `LLM_BASE_URL`,
`LLM_API_KEY`, `LLM_MODEL` in the console. The admin's login code appears in `liara logs`.

Create it again with: `liara network create`, then `liara app create --platform docker --plan small-g2
--feature-plan basic --network <name>`, then `liara disk create --name data --size 1`.
