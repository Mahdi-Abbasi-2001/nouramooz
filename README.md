# Nouramooz (نورآموز)

AI study companion for Payame Noor University students: turns past exam papers into a structured question bank,
shows which topics and questions repeat, builds PNU-style mock exams, explains mistakes with textbook page
citations, and schedules spaced review (FSRS). Web app + Bale bot.

Status: **base complete with the "Calm study" design** (`docs/design/`). Rule-based daily study plan built; the AI coach agent is only planned (`docs/study-coach-plan.md`).
See `docs/design/handoff.md` for the design tokens and `docs/design-pack.md` for the screens and flows.

## Run locally (no Docker, no LLM key needed for the demo)

```bash
# API
cd api && uv venv --python 3.12 .venv && uv pip install -p .venv -e ".[dev]"
export DEV_MODE=true DATABASE_URL=sqlite:///./demo.db ADMIN_PHONES=09120000000 JOBS_INLINE=true
.venv/bin/python -m scripts.seed_demo          # demo course with 3 terms of questions
.venv/bin/uvicorn app.main:app --port 8000

# Web (new terminal)
cd web && npm install && NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev
```

Open http://localhost:3000. Log in with any mobile number; the dev OTP code is `12345`
(the number in `ADMIN_PHONES` gets admin rights).

## Run everything with Docker

```bash
cp .env.example .env     # fill POSTGRES_PASSWORD, JWT_SECRET, BOT_SECRET, LLM_* and BALE_BOT_TOKEN
docker compose up --build
```

`DEV_MODE=true` is for your own computer: it permits the development secrets written in this repository and the
login code `12345`. Without it the API refuses to start unless `JWT_SECRET` and `BOT_SECRET` are long random values.

## Real papers (needs an LLM)

Set `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_VISION_MODEL`, `EMBEDDING_MODEL` to any OpenAI-compatible
endpoint reachable from Iran. Then in `/admin`: create the course and its topics (chapters of the textbook),
upload a past paper, review the parsed questions (lowest confidence first), approve, then press
"update repeat grouping". Add the course textbook under «کتاب درسی» (only a book you may use); the tutor and
explanations then cite its page numbers.

## OCR engine choice

`python -m scripts.ocr_benchmark data/ocr_gold --engines tesseract vision_llm` compares engines by character error
rate on hand-transcribed pages (`page01.png` + `page01.txt`). Set `OCR_ENGINE` to the winner.

## Tests

```bash
cd api && .venv/bin/python -m pytest        # API flow tests use a fake LLM
cd bot && ../api/.venv/bin/python -m pytest test_bot.py --rootdir .
cd web && npx tsc --noEmit
api/.venv/bin/python -m pytest e2e          # browser journeys; build the web app first
```

Parsing accuracy on hand-checked questions: `python -m scripts.accuracy` (run in `api/`).

## Layout

`api/` FastAPI + SQLAlchemy (pipeline in `app/pipeline`, OCR engines in `app/ocr`, FSRS in `app/srs`) ·
`web/` Next.js minimal UI · `bot/` Bale bot · `docs/` design pack and OpenAPI · `infra/` reserved for deploy config.

## Before launch (not done yet)

A real SMS provider for login codes (`send_sms` in `routers/auth.py`), deployment on an Iranian server
(`docs/deploy.md`), permission from the PNU cultural office for using past papers, and a measured parsing accuracy.
