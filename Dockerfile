# TS6Hambot als Container. Nur die Python-Standardbibliothek, deshalb kein pip.
FROM python:3.12-alpine

# tzdata für die Uhrzeiten in Konsole und Statistik
RUN apk add --no-cache tzdata \
 && adduser -D -u 1000 hambot \
 && mkdir -p /daten /zertifikat \
 && chown hambot:hambot /daten /zertifikat \
 && printf '#!/bin/sh\nexec python /app/start.py reset-password "$@"\n' > /usr/local/bin/reset-password \
 && printf '#!/bin/sh\nexec python /app/start.py ts-zertifikat "$@"\n' > /usr/local/bin/ts-zertifikat \
 && chmod 755 /usr/local/bin/reset-password /usr/local/bin/ts-zertifikat

WORKDIR /app
COPY start.py ./
COPY hambot ./hambot
COPY sprachen ./sprachen

# Einstellungen, Daten und das Zertifikat der Webseite liegen in /daten (eigenes Volume, bleibt beim Aktualisieren).
ENV HAMBOT_DATEN=/daten \
    HAMBOT_DOCKER=1 \
    HAMBOT_PORT=8443 \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

USER hambot
EXPOSE 8443
CMD ["python", "/app/start.py"]
