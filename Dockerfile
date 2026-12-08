# report-portal image — a tiny Starlette/uvicorn aggregator. No DB, no embeddings;
# it only fetches each source's /portal_manifest over HTTP and renders a card grid.
FROM python:3.13-slim@sha256:b04b5d7233d2ad9c379e22ea8927cd1378cd15c60d4ef876c065b25ea8fb3bf3

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY portal.py /app/portal.py
COPY guides /app/guides
COPY nas_monitor.py /app/nas_monitor.py
COPY monitor /app/monitor

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

EXPOSE 8080

CMD ["python", "portal.py"]
