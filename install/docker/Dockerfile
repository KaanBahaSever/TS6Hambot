# TS6Hambot as a container. Standard library only, so no pip.
FROM python:3.12-alpine

# tzdata for the times in the console and statistics
RUN apk add --no-cache tzdata \
 && adduser -D -u 1000 hambot \
 && mkdir -p /data /cert \
 && chown hambot:hambot /data /cert \
 && printf '#!/bin/sh\nexec python /app/start.py reset-password "$@"\n' > /usr/local/bin/reset-password \
 && printf '#!/bin/sh\nexec python /app/start.py ts-cert "$@"\n' > /usr/local/bin/ts-cert \
 && chmod 755 /usr/local/bin/reset-password /usr/local/bin/ts-cert

WORKDIR /app
COPY start.py ./
COPY hambot ./hambot
COPY languages ./languages
COPY CHANGELOG*.md ./

# Settings, data and the dashboard certificate live in /data (own volume, kept on updates).
ENV HAMBOT_DATA=/data \
    HAMBOT_DOCKER=1 \
    HAMBOT_PORT=8443 \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

USER hambot
EXPOSE 8443
CMD ["python", "/app/start.py"]
