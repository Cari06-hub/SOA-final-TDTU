# gateway.py (Chạy tại root: python gateway.py)
import http.server
import urllib.request
import urllib.error

PORT = 8000
ROUTES = {
    "/api/auth": "http://localhost:8001",
    "/api/fee": "http://localhost:8002",
    "/api/otp": "http://localhost:8003",
    "/api/payment": "http://localhost:8004",
}

class GatewayHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory="ui", **kwargs)

    def do_GET(self): 
        if self.path in ["/", ""]:
            self.send_response(302)
            self.send_header("Location", "/login.html")
            self.end_headers()
            return
        self._proxy()

    def do_POST(self): self._proxy()
    def do_OPTIONS(self): self._proxy()

    def _proxy(self):
        for prefix, target_host in ROUTES.items():
            if self.path.startswith(prefix):
                dest_url = target_host + self.path[len(prefix):]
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
                    self.wfile.write(f"Bad Gateway: {str(e)}".encode("utf-8"))
                return
        
        super().do_GET()

if __name__ == "__main__":
    print(f"API Gateway dang chay tai: http://localhost:{PORT}")
    http.server.HTTPServer(("", PORT), GatewayHandler).serve_forever()
