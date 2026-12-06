FROM php:8.3-cli-alpine
RUN apk add --no-cache libpq \
 && apk add --no-cache --virtual .build libpq-dev \
 && docker-php-ext-install pdo_pgsql \
 && apk del .build
WORKDIR /app
COPY lib ./lib
COPY public ./public
ENV PHP_CLI_SERVER_WORKERS=8 SERVICE_NAME=fee-service
EXPOSE 8002
HEALTHCHECK --interval=10s --timeout=3s --retries=5 CMD wget -qO- http://127.0.0.1:8002/health || exit 1
CMD ["php", "-S", "0.0.0.0:8002", "public/index.php"]
