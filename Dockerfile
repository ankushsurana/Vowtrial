FROM node:22-bookworm-slim AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 VOWTRAIL_STATIC_DIR=/app/frontend/dist
WORKDIR /app/backend
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
RUN useradd --uid 10001 --create-home vowtrail && mkdir -p /data && chown vowtrail:vowtrail /data
COPY --chown=vowtrail:vowtrail backend/app ./app
COPY --chown=vowtrail:vowtrail backend/agent.py backend/worker.py ./
COPY --from=web --chown=vowtrail:vowtrail /web/dist /app/frontend/dist
USER vowtrail
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
