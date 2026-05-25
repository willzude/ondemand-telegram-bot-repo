# Lightweight Python base image — small download, fast startup.
FROM python:3.12-slim

# Don't buffer stdout/stderr — logs appear in OnDemand's log viewer immediately.
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

# Install dependencies first (better Docker layer caching — only rebuilds this
# layer when requirements.txt actually changes, not on every code edit).
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the code.
COPY bot.py ondemand_client.py ./

# OnDemand Serverless's Target Port. Must match the PORT env var set in the
# OnDemand endpoint config (default 8080).
EXPOSE 8080

CMD ["python", "bot.py"]