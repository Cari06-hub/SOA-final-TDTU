#!/usr/bin/env bash
# Chạy toàn bộ hệ thống KHÔNG dùng Docker (Linux/macOS).
# Yêu cầu: PostgreSQL (user postgres/123456 hoặc đặt DB_*), PHP 8.1+ (pdo_pgsql), Python 3.10+, JDK 17+, Maven.
#   ./scripts/run_local.sh start     # khởi động (tự build Payment Service, tự cài thư viện Python)
#   ./scripts/run_local.sh stop      # dừng
#   ./scripts/run_local.sh reset-db  # tạo lại 4 database + dữ liệu mẫu
#   ./scripts/run_local.sh status
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
RUN="$ROOT/.run"
mkdir -p "$RUN"

export DB_HOST="${DB_HOST:-localhost}" DB_PORT="${DB_PORT:-5432}" DB_USER="${DB_USER:-postgres}" DB_PASSWORD="${DB_PASSWORD:-123456}"
export JWT_SECRET="${JWT_SECRET:-dev-only-change-me-jwt-secret}" INTERNAL_API_KEY="${INTERNAL_API_KEY:-dev-only-internal-key}"
export SMTP_HOST="${SMTP_HOST:-localhost}" SMTP_PORT="${SMTP_PORT:-1025}"
export EMAIL_TRANSPORT="${EMAIL_TRANSPORT:-provider}" EMAIL_PROVIDER_URL="${EMAIL_PROVIDER_URL:-http://localhost:9000}"
export EMAIL_PROVIDER_API_KEY="${EMAIL_PROVIDER_API_KEY:-dev-only-provider-api-key}" EMAIL_WEBHOOK_SECRET="${EMAIL_WEBHOOK_SECRET:-dev-only-webhook-secret}"
[ -f "$ROOT/.env" ] && set -a && . "$ROOT/.env" && set +a

start_bg() { # name, dir, command...
  local name=$1 dir=$2; shift 2
  (cd "$dir" || exit 1; nohup "$@" >"$RUN/$name.log" 2>&1 & echo $! >"$RUN/$name.pid")
  echo "  - $name (log: .run/$name.log)"
}

wait_http() {
  for _ in $(seq 1 60); do curl -fs "$1" >/dev/null 2>&1 && return 0; sleep 0.5; done
  echo "  ! $1 chưa sẵn sàng, xem log trong .run/"; return 1
}

case "${1:-start}" in
  reset-db)
    for f in "$ROOT"/db/init/0*.sql; do
      PGPASSWORD="$DB_PASSWORD" psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d postgres -q -v ON_ERROR_STOP=1 -f "$f" 2>&1 | grep -v NOTICE || true
    done
    echo "Đã tạo lại db_auth, db_fee, db_otp, db_payment + dữ liệu mẫu."
    ;;
  start)
    "$0" stop >/dev/null 2>&1 || true
    PGPASSWORD="$DB_PASSWORD" psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d postgres -tAc \
      "SELECT 1 FROM pg_database WHERE datname='db_payment'" | grep -q 1 || "$0" reset-db
    python3 -c "import fastapi, uvicorn, psycopg2, aiosmtpd, httpx, jose" 2>/dev/null || \
      python3 -m pip install -q -r "$ROOT/services/otp_service/requirements.txt" -r "$ROOT/services/email_provider/requirements.txt" aiosmtpd
    [ -f "$ROOT/services/payment_service/target/payment-service.jar" ] || \
      (cd "$ROOT/services/payment_service" && mvn -q -DskipTests package)
    echo "Khởi động:"
    [ "$SMTP_HOST" = "localhost" ] && start_bg mail-sink "$ROOT" python3 tools/mail_sink.py
    PHP_CLI_SERVER_WORKERS=8 DB_NAME=db_auth SERVICE_NAME=auth-service start_bg auth "$ROOT/services/auth_service" php -S 0.0.0.0:8001 public/index.php
    PHP_CLI_SERVER_WORKERS=8 DB_NAME=db_fee SERVICE_NAME=fee-service start_bg fee "$ROOT/services/fee_service" php -S 0.0.0.0:8002 public/index.php
    PROVIDER_API_KEY="$EMAIL_PROVIDER_API_KEY" PROVIDER_WEBHOOK_SECRET="$EMAIL_WEBHOOK_SECRET" \
      PROVIDER_WEBHOOK_URL=http://localhost:8000/webhooks/email-provider PROVIDER_RATE_LIMIT_PER_MINUTE="${EMAIL_PROVIDER_RATE_LIMIT:-120}" \
      start_bg email-provider "$ROOT/services/email_provider" python3 -m uvicorn provider.main:app --host 0.0.0.0 --port 9000 --no-access-log
    DB_NAME=db_otp start_bg otp "$ROOT/services/otp_service" python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8003 --workers 2 --no-access-log
    DB_NAME=db_payment start_bg payment "$ROOT/services/payment_service" java -jar target/payment-service.jar
    start_bg gateway "$ROOT" python3 gateway/gateway.py
    wait_http http://localhost:8000/health && echo "Sẵn sàng: http://localhost:8000  (hộp thư dev: http://localhost:8025)"
    ;;
  stop)
    for f in "$RUN"/*.pid; do [ -f "$f" ] && kill "$(cat "$f")" 2>/dev/null; rm -f "$f"; done
    # php -S với workers / uvicorn workers sinh tiến trình con
    pkill -f "php -S 0.0.0.0:800[12]" 2>/dev/null || true
    pkill -f "uvicorn app.main:app" 2>/dev/null || true
    pkill -f "uvicorn provider.main:app" 2>/dev/null || true
    pkill -f "tools/mail_sink.py" 2>/dev/null || true
    pkill -f "gateway/gateway.py" 2>/dev/null || true
    pkill -f "target/payment-service.jar" 2>/dev/null || true
    echo "Đã dừng."
    ;;
  status)
    curl -s http://localhost:8000/health || echo "Gateway không chạy"; echo
    ;;
  *) echo "Dùng: $0 {start|stop|reset-db|status}"; exit 1 ;;
esac
