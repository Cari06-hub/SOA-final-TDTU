import http.server
import urllib.request
import urllib.error
import re
import os

PORT = 8000
REST_MAP = [
    # Auth
    (r"^/api/v1/auth/login/?$", "http://localhost:8001/login.php"),
    (r"^/api/v1/auth/users/?$", "http://localhost:8001/createUser.php"),
    (r"^/api/v1/auth/users/me/?$", "http://localhost:8001/getBalance.php"),
    (r"^/api/v1/auth/users/([^/]+)/deduct/?$", r"http://localhost:8001/deduct_balance.php"),
    (r"^/api/v1/auth/users/([^/]+)/refund/?$", r"http://localhost:8001/refund_balance.php"),
    # Fee
    (r"^/api/v1/fees/?$", "http://localhost:8002/createFee.php"),
    (r"^/api/v1/fees/students/?$", "http://localhost:8002/createStudent.php"),
    (r"^/api/v1/fees/students/([^/]+)/?$", r"http://localhost:8002/lookup.php?mssv=\1"),
    (r"^/api/v1/fees/([^/]+)/status/?$", r"http://localhost:8002/check_fee_status.php?ma_hp=\1"),
    (r"^/api/v1/fees/([^/]+)/?$", r"http://localhost:8002/updateFee.php?ma_hp=\1"),
    # OTP
    (r"^/api/v1/otp/send/?$", "http://localhost:8003/send-otp"),
    (r"^/api/v1/otp/verify/?$", "http://localhost:8003/verify-otp"),
    (r"^/api/v1/otp/confirm-email/?$", "http://localhost:8003/send-confirmation"),
    # Payment
    (r"^/api/v1/payments/?$", "http://localhost:8004/createPayment"),
    (r"^/api/v1/payments/confirm/?$", "http://localhost:8004/payment"),
    (r"^/api/v1/payments/history/?$", "http://localhost:8004/history"),
]
ROUTES = {
    "/api/auth": "http://localhost:8001",
    "/api/fee": "http://localhost:8002",
    "/api/otp": "http://localhost:8003",
    "/api/payment": "http://localhost:8004",
}

UI_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui")

class GatewayHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=UI_DIR, **kwargs)

    def do_GET(self):
        if self.path in ["/", ""]:
            self.send_response(302)
            self.send_header("Location", "/login.html")
            self.end_headers()
            return
        self._proxy()

    def do_POST(self): self._proxy()
    def do_PATCH(self): self._proxy()
    def do_DELETE(self): self._proxy()
    def do_OPTIONS(self): self._proxy()

    def _resolve_dest_url(self, path):
        # Strip query string for matching
        path_no_qs = path.split("?")[0]
        qs = path[len(path_no_qs):]  # includes "?" if present

        if self.command in ("GET", "OPTIONS"):
            list_routes = [
                (r"^/api/v1/auth/users/me/?$", "http://localhost:8001/getBalance.php"),
                (r"^/api/v1/auth/users/?$", "http://localhost:8001/listUsers.php"),
                (r"^/api/v1/fees/students/?$", "http://localhost:8002/listStudents.php"),
                (r"^/api/v1/fees/?$", "http://localhost:8002/listFees.php"),
                (r"^/api/v1/payments/history/?$", "http://localhost:8004/history"),
            ]
            for pattern, replacement in list_routes:
                if re.match(pattern, path_no_qs):
                    dest = replacement
                    if qs:
                        dest += qs
                    return dest

        if self.command == "DELETE":
            delete_routes = [
                (r"^/api/v1/auth/users/([^/]+)/?$", r"http://localhost:8001/deleteUser.php?id=\1"),
                (r"^/api/v1/fees/students/([^/]+)/?$", r"http://localhost:8002/deleteStudent.php?mssv=\1"),
                (r"^/api/v1/fees/([^/]+)/?$", r"http://localhost:8002/deleteFee.php?ma_hp=\1"),
            ]
            for pattern, replacement in delete_routes:
                if re.match(pattern, path_no_qs):
                    return re.sub(pattern, replacement, path_no_qs)

        if self.command in ("PATCH", "OPTIONS"):
            patch_routes = [
                (r"^/api/v1/auth/users/([^/]+)/?$", r"http://localhost:8001/editUser.php?id=\1"),
                (r"^/api/v1/fees/students/([^/]+)/?$", r"http://localhost:8002/editStudent.php?mssv=\1"),
                (r"^/api/v1/fees/([^/]+)/?$", r"http://localhost:8002/editFee.php?ma_hp=\1"),
            ]
            for pattern, replacement in patch_routes:
                if re.match(pattern, path_no_qs):
                    return re.sub(pattern, replacement, path_no_qs)

        for pattern, replacement in REST_MAP:
            if re.match(pattern, path_no_qs):
                dest = re.sub(pattern, replacement, path_no_qs)
                if qs:
                    dest += qs
                return dest
        for prefix, target_host in ROUTES.items():
            if path.startswith(prefix):
                return target_host + path[len(prefix):]
        return None

    def _proxy(self):
        dest_url = self._resolve_dest_url(self.path)
        if not dest_url:
            super().do_GET()
            return

        content_len = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_len) if content_len > 0 else None

        req = urllib.request.Request(dest_url, data=body, method=self.command)
        for k, v in self.headers.items():
            if k.lower() not in ['host', 'content-length']:
                req.add_header(k, v)
        try:
            with urllib.request.urlopen(req) as resp:
                self.send_response(resp.status)
                for k, v in resp.headers.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(resp.read())
        except urllib.error.HTTPError as e:
            self.send_response(e.code)
            for k, v in e.headers.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(e.read())
        except Exception as e:
            self.send_response(502)
            self.end_headers()
            self.wfile.write(f'{{"status":"error","message":"Bad Gateway: {str(e)}"}}'.encode("utf-8"))

if __name__ == "__main__":
    print(f"API Gateway dang chay tai: http://localhost:{PORT}")
    http.server.HTTPServer(("", PORT), GatewayHandler).serve_forever()
