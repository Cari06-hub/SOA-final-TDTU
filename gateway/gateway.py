"""API GATEWAY (port 8000) — điểm vào duy nhất của hệ thống.

Chức năng:
  * Định tuyến /api/v1/* tới đúng microservice (Auth, Fee, Payment, OTP/Notification)
  * Chuyển tiếp webhook của nhà cung cấp email (POST /webhooks/email-provider) tới OTP Service
  * CHẶN mọi đường dẫn /internal/* (API nội bộ giữa các service không được lộ ra ngoài)
  * Sinh / chuyển tiếp X-Request-ID để truy vết 1 request xuyên suốt các service
  * Log truy cập dạng JSON, khóa tạm IP đăng nhập sai nhiều lần (chống dò mật khẩu)
  * Phục vụ giao diện web tĩnh (thư mục ui/) và GET /health tổng hợp
  * Xử lý đa luồng (ThreadingHTTPServer) để các request đồng thời thực sự chạy song song

Chỉ dùng thư viện chuẩn Python.
"""
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from collections import defaultdict, deque
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.getenv("PORT", "8000"))
UI_DIR = os.getenv("UI_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ui"))
UPSTREAM_TIMEOUT = float(os.getenv("UPSTREAM_TIMEOUT", "45"))
LOGIN_MAX_FAILURES = int(os.getenv("LOGIN_MAX_FAILURES_PER_MINUTE", "10"))

SERVICES = {
    "auth": os.getenv("AUTH_SERVICE_URL", "http://localhost:8001"),
    "fee": os.getenv("FEE_SERVICE_URL", "http://localhost:8002"),
    "otp": os.getenv("OTP_SERVICE_URL", "http://localhost:8003"),
    "payment": os.getenv("PAYMENT_SERVICE_URL", "http://localhost:8004"),
}

# (regex đường dẫn public, service đích). Path được giữ nguyên khi chuyển tiếp.
ROUTES = [
    (re.compile(r"^/api/v1/(auth|users)(/|$)"), "auth"),
    (re.compile(r"^/api/v1/(students|fees)(/|$)"), "fee"),
    (re.compile(r"^/api/v1/payments(/|$)"), "payment"),
    (re.compile(r"^/api/v1/notifications(/|$)"), "otp"),
]
# Webhook từ nhà cung cấp email (bên thứ ba) đi vào qua Gateway; OTP Service tự kiểm tra chữ ký HMAC.
WEBHOOK_ROUTES = {"/webhooks/email-provider": "otp"}

HOP_BY_HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers",
              "transfer-encoding", "upgrade", "host", "content-length"}

_login_failures: dict[str, deque] = defaultdict(deque)
_login_lock = threading.Lock()


def log(**fields):
    fields = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "service": "api-gateway", **fields}
    print(json.dumps(fields, ensure_ascii=False), flush=True)


def login_blocked(ip: str) -> bool:
    """Chống dò mật khẩu: quá LOGIN_MAX_FAILURES lần đăng nhập SAI trong 60 giây từ 1 IP thì tạm khóa."""
    now = time.time()
    with _login_lock:
        q = _login_failures[ip]
        while q and q[0] < now - 60:
            q.popleft()
        return len(q) >= LOGIN_MAX_FAILURES


def record_login_failure(ip: str) -> None:
    with _login_lock:
        _login_failures[ip].append(time.time())


class Gateway(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "iBankingGateway/2.0"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=UI_DIR, **kwargs)

    # ---------------------------------------------------------------- helpers
    def log_message(self, fmt, *args):  # tắt log mặc định, dùng log JSON
        pass

    def _rid(self) -> str:
        if not hasattr(self, "_request_id"):
            incoming = self.headers.get("X-Request-ID", "")
            self._request_id = incoming if re.fullmatch(r"[A-Za-z0-9\-_.]{8,64}", incoming) else uuid.uuid4().hex[:16]
        return self._request_id

    def _send_json(self, status: int, body: dict):
        data = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=UTF-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Request-ID", self._rid())
        self.end_headers()
        self.wfile.write(data)
        return status

    def _error(self, status: int, code: str, message: str):
        return self._send_json(status, {"status": "error", "error": {"code": code, "message": message},
                                        "request_id": self._rid()})

    def end_headers(self):
        # Header bảo mật cơ bản cho mọi response (cả file tĩnh)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

    # ---------------------------------------------------------------- dispatch
    def _handle(self):
        started = time.perf_counter()
        path = self.path.split("?", 1)[0]
        status, target = 0, None
        try:
            if path.startswith("/internal"):
                status = self._error(404, "NOT_FOUND", "Không tìm thấy endpoint")
            elif path == "/health":
                status = self._health()
            elif path in WEBHOOK_ROUTES:
                target = WEBHOOK_ROUTES[path]
                status = (self._proxy(SERVICES[target]) if self.command == "POST"
                          else self._error(405, "METHOD_NOT_ALLOWED", "Webhook chỉ nhận POST"))
            elif path.startswith("/api/"):
                is_login = path.rstrip("/") == "/api/v1/auth/login" and self.command == "POST"
                target = next((svc for rx, svc in ROUTES if rx.match(path)), None)
                if target is None:
                    status = self._error(404, "NOT_FOUND", "Không tìm thấy API")
                elif is_login and login_blocked(self.client_address[0]):
                    status = self._error(429, "TOO_MANY_REQUESTS", "Đăng nhập sai quá nhiều lần, vui lòng thử lại sau 1 phút")
                else:
                    status = self._proxy(SERVICES[target])
                    if is_login and status == 401:
                        record_login_failure(self.client_address[0])
            elif self.command in ("GET", "HEAD"):
                if path == "/":
                    self.send_response(302)
                    self.send_header("Location", "/login.html")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    status = 302
                else:
                    super().do_GET() if self.command == "GET" else super().do_HEAD()
                    status = 200
            else:
                status = self._error(405, "METHOD_NOT_ALLOWED", "Phương thức không được hỗ trợ")
        finally:
            if path.startswith(("/api/", "/internal", "/health", "/webhooks/")):
                log(level="info", request_id=self._rid(), msg="request", method=self.command, path=path,
                    upstream=target, status=status, client=self.client_address[0],
                    duration_ms=round((time.perf_counter() - started) * 1000, 1))

    def _proxy(self, base: str) -> int:
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else None
        req = urllib.request.Request(base + self.path, data=body, method=self.command)
        for k, v in self.headers.items():
            if k.lower() not in HOP_BY_HOP and k.lower() != "x-internal-key":
                req.add_header(k, v)
        req.add_header("X-Request-ID", self._rid())
        req.add_header("X-Forwarded-For", self.client_address[0])
        try:
            with urllib.request.urlopen(req, timeout=UPSTREAM_TIMEOUT) as resp:
                return self._relay(resp.status, resp.headers, resp.read())
        except urllib.error.HTTPError as e:
            return self._relay(e.code, e.headers, e.read())
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            log(level="error", request_id=self._rid(), msg="upstream_unavailable", upstream=base, error=str(e))
            return self._error(503, "SERVICE_UNAVAILABLE", "Dịch vụ tạm thời không khả dụng, vui lòng thử lại")

    def _relay(self, status, headers, data: bytes) -> int:
        self.send_response(status)
        for k, v in headers.items():
            if k.lower() not in HOP_BY_HOP and k.lower() not in ("server", "date", "x-request-id"):
                self.send_header(k, v)
        self.send_header("X-Request-ID", self._rid())
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)
        return status

    def _health(self) -> int:
        result = {}
        for name, base in SERVICES.items():
            try:
                with urllib.request.urlopen(base + "/health", timeout=3) as r:
                    result[name] = "UP" if r.status == 200 else f"HTTP {r.status}"
            except Exception as e:  # noqa: BLE001
                result[name] = f"DOWN ({type(e).__name__})"
        up = all(v == "UP" for v in result.values())
        return self._send_json(200 if up else 503, {"status": "success" if up else "error",
                                                    "data": {"gateway": "UP", "services": result}})

    do_GET = do_POST = do_PATCH = do_DELETE = do_PUT = do_HEAD = _handle

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, Idempotency-Key, X-Request-ID")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, DELETE, OPTIONS")
        self.send_header("Content-Length", "0")
        self.end_headers()


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128


if __name__ == "__main__":
    log(level="info", msg="started", port=PORT, ui_dir=os.path.abspath(UI_DIR), services=SERVICES)
    try:
        Server(("0.0.0.0", PORT), Gateway).serve_forever()
    except KeyboardInterrupt:
        sys.exit(0)
