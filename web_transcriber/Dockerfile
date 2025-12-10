FROM python:3.10-slim-bookworm

# Install system dependencies
# ffmpeg is required for audio processing
RUN apt-get update && apt-get install -y \
    ffmpeg \
    supervisor \
    tzdata \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Create logs directory
RUN mkdir -p /app/logs

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Create directory for database (if not using a volume) or ensure permissions
# But typically we mount a volume to /app/data or something.
# For now, the DB is in /app/transcripts.db. 
# The user should mount a volume for persistence if they want to keep the DB across rebuilds.

# Expose the web port
EXPOSE 5000

# Run supervisor
CMD ["supervisord", "-c", "supervisord.conf"]