# The website, the database and the approvals, for a small server. Not for making films: no Blender, no voices, no Claude.
# NOT TESTED: Docker is not installed on the owner's Mac (25 December 2026). Build and try it before trusting it:
#   docker compose -f deploy/compose.yaml up --build
FROM node:22-slim AS web
RUN npm install -g pnpm@12.29.0
WORKDIR /web
COPY web/package.json web/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY web/ ./
RUN pnpm build

FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
WORKDIR /app
# what must stay out (data, keys, tests) is listed in deploy/Dockerfile.dockerignore
COPY . .
# -e, because the app finds its config and brand folders next to its code. cryptography checks Google's signature on the login.
RUN pip install --no-cache-dir -e . cryptography
COPY --from=web /web/dist web/dist
RUN useradd --uid 10001 --no-create-home studio && mkdir /data && chown studio /data
USER studio
ENV LUXE_DATA=/data LUXE_PORT=8080 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 TZ=Asia/Kolkata
VOLUME /data
EXPOSE 8080
# The database is SQLite: run ONE copy of this container, on a real disk. Never on a Cloud Storage folder.
CMD ["python", "deploy/serve.py"]
