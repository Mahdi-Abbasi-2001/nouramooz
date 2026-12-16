# The whole app in one container, for a small demo on a platform that runs a single image (e.g. Liara).
# Data lives in /data (mount a disk there). For real use, see docker-compose.prod.yml.
FROM node:22-slim AS web
WORKDIR /web
COPY web/package*.json ./
RUN npm ci
COPY web/ .
ENV NEXT_PUBLIC_API_URL=/api
RUN npm run build

FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-fas \
    && rm -rf /var/lib/apt/lists/*
COPY --from=caddy:2 /usr/bin/caddy /usr/local/bin/caddy
COPY --from=web /usr/local/bin/node /usr/local/bin/node
WORKDIR /app/api
COPY api/pyproject.toml .
RUN mkdir app && touch app/__init__.py && pip install --no-cache-dir -e . && rm -rf app
COPY api/ .
COPY --from=web /web/.next/standalone /app/web
COPY --from=web /web/.next/static /app/web/.next/static
COPY --from=web /web/public /app/web/public
COPY infra/single/ /app/single/
COPY bot/bot.py /app/bot/bot.py
ENV DATABASE_URL=sqlite:////data/nouramooz.db UPLOAD_DIR=/data/uploads JOBS_INLINE=true
EXPOSE 8080
CMD ["bash", "/app/single/start.sh"]
