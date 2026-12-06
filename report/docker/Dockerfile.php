# Image dùng chung cho Auth Service và Fee Service (PHP 8 + PDO PostgreSQL)
FROM php:8.3-cli
RUN apt-get update && apt-get install -y --no-install-recommends libpq-dev \
    && docker-php-ext-install pdo_pgsql \
    && rm -rf /var/lib/apt/lists/*
ARG SERVICE_DIR
WORKDIR /app
COPY ${SERVICE_DIR}/ /app/
ARG PORT
ENV PORT=${PORT} PHP_CLI_SERVER_WORKERS=8
CMD ["sh", "-c", "php -S 0.0.0.0:${PORT} -t /app"]
