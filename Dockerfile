# One image for all our Python services (Prefect server, batch flows, AIS worker).
FROM python:3.12-slim

WORKDIR /app

# Install dependencies first: this layer is cached, so code changes rebuild in seconds.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Then copy the project code.
COPY . .

# Logs appear immediately (no buffering) in `docker compose logs`.
ENV PYTHONUNBUFFERED=1
