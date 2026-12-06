"""Hộp thư giả lập cho môi trường dev/test khi KHÔNG dùng Docker.

  - SMTP server  : localhost:1025  (OTP Service gửi mail vào đây)
  - Web + API    : http://localhost:8025  (xem email; API tương thích một phần Mailpit:
                   GET /api/v1/messages, GET /api/v1/message/{ID}, DELETE /api/v1/messages)

Chạy:  python tools/mail_sink.py      (cần: pip install aiosmtpd)
Trong Docker Compose dùng Mailpit thật (axllent/mailpit) với cùng cổng & API.
"""
import json
import threading
import uuid
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from aiosmtpd.controller import Controller

MESSAGES: list[dict] = []
LOCK = threading.Lock()


class SmtpHandler:
    async def handle_DATA(self, server, session, envelope):
        msg = BytesParser(policy=policy.default).parsebytes(envelope.content)
        text = msg.get_body(preferencelist=("plain",))
        html = msg.get_body(preferencelist=("html",))
        item = {
            "ID": uuid.uuid4().hex,
            "From": {"Address": envelope.mail_from},
            "To": [{"Address": a} for a in envelope.rcpt_tos],
            "Subject": str(msg["Subject"]),
            "Created": datetime.now(timezone.utc).isoformat(),
            "Text": text.get_content() if text else "",
            "HTML": html.get_content() if html else "",
        }
        with LOCK:
            MESSAGES.insert(0, item)
            del MESSAGES[500:]
        return "250 OK"


class Http(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_DELETE(self):
        with LOCK:
            MESSAGES.clear()
        self._json({"ok": True})

    def do_GET(self):
        with LOCK:
            msgs = list(MESSAGES)
        if self.path.startswith("/api/v1/messages"):
            summary = [{k: m[k] for k in ("ID", "From", "To", "Subject", "Created")} for m in msgs]
            return self._json({"total": len(summary), "messages": summary})
        if self.path.startswith("/api/v1/message/"):
            mid = self.path.rsplit("/", 1)[-1]
            for m in msgs:
                if m["ID"] == mid:
                    return self._json(m)
            return self._json({"error": "not found"}, 404)
        if self.path.startswith("/view/"):
            mid = self.path.rsplit("/", 1)[-1]
            m = next((m for m in msgs if m["ID"] == mid), None)
            body = (m["HTML"] or f"<pre>{escape(m['Text'])}</pre>") if m else "Not found"
            data = body.encode()
        else:
            rows = "".join(
                f"<tr><td>{escape(m['Created'][11:19])}</td><td>{escape(', '.join(t['Address'] for t in m['To']))}</td>"
                f"<td><a href='/view/{m['ID']}' target='v'>{escape(m['Subject'])}</a></td></tr>" for m in msgs)
            data = (f"<!doctype html><meta charset=utf-8><meta http-equiv=refresh content=5><title>Mail sink</title>"
                    f"<body style='font-family:sans-serif;display:flex;gap:16px;margin:16px'><div style='flex:1'>"
                    f"<h2>📬 Hộp thư dev ({len(msgs)})</h2><table border=1 cellpadding=6 style='border-collapse:collapse'>"
                    f"<tr><th>Giờ (UTC)</th><th>Tới</th><th>Tiêu đề</th></tr>{rows}</table></div>"
                    f"<iframe name=v style='flex:1;height:90vh;border:1px solid #ccc'></iframe></body>").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    controller = Controller(SmtpHandler(), hostname="0.0.0.0", port=1025)
    controller.start()
    print("Mail sink: SMTP :1025 | Web/API http://localhost:8025")
    ThreadingHTTPServer(("0.0.0.0", 8025), Http).serve_forever()
