FROM php:8.3-cli-alpine
RUN apk add --no-cache libpq \
 && apk add --no-cache --virtual .build libpq-dev \
 && docker-php-ext-install pdo_pgsql \
 && apk del .build
WORKDIR /app
COPY lib ./lib
COPY public ./public
ENV PHP_CLI_SERVER_WORKERS=8 SERVICE_NAME=auth-service
EXPOSE 8001
HEALTHCHECK --interval=10s --timeout=3s --retries=5 CMD wget -qO- http://127.0.0.1:8001/health || exit 1
CMD ["php", "-S", "0.0.0.0:8001", "public/index.php"]
