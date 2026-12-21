from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
import json, webbrowser, sys, secrets

if not Path(__file__).with_name("shop.db").exists():
    from build import build

    build()
from analysis import run
from diagnosis import report, respond
from routing import live
import getpass

import center
planner = None
token = secrets.token_hex(16)


class Handler(BaseHTTPRequestHandler):
    def reply(self, data, typ):
        self.send_response(200)
        self.send_header("Content-Type", typ + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options","DENY")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/favicon.ico":
            self.send_response(204)
            self.send_header("X-Frame-Options","DENY")
            self.end_headers()
            return
        file = {
            "/": "index.html", "/tasks": "tasks.html",
            "/explore": "explore.html",
            "/research": "delivery.html",
            "/monthly": "monthly.html",
        }.get(self.path)
        if not file or self.headers.get("Host") != address:
            return self.send_error(404)
        self.reply(
            Path(file)
            .read_bytes()
            .replace(b"SESSION_TOKEN", token.encode())
            .replace(
                b"APP_MODE",
                (
                    "混合模式，模糊归因可能发送问题和汇总结果至 DeepSeek"
                    if planner
                    else "离线模式，不调用模型"
                ).encode(),
            ),
            "text/html",
        )

    def do_POST(self):
        if (
            self.path not in ("/ask","/diagnose","/jobs")
            or self.headers.get("Host") != address
            or self.headers.get("X-Session") != token
        ):
            return self.send_error(403)
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if not 0 < n < 16384:
                raise ValueError()
            data = json.loads(self.rfile.read(n))
            if self.path=="/jobs":
                try:z=center.handle(data)
                except Exception as exc:z=dict(error=str(exc))
                return self.reply(json.dumps(z).encode(),"application/json")
            z = (report(data["m"],data.get("c"),data.get("s")) if self.path=="/diagnose" else respond(data["q"],data.get("state"),run,planner))
        except Exception:
            z = dict(
                text="无法完成核对。请清空对话并重新指定月份和单个指标。",
                state={},
                status="error",
                steps=[],
                sql=[],
            )
        self.reply(json.dumps(z, ensure_ascii=False).encode(), "application/json")


if __name__ == "__main__":
    if "--live" in sys.argv:
        key = getpass.getpass("DeepSeek Key: ").strip()
        if not key:
            sys.exit()
        planner = live("deepseek-flash", key)
    app = HTTPServer(("127.0.0.1", 0), Handler)
    address = "127.0.0.1:" + str(app.server_port)
    print("http://" + address, flush=True)
    if "--test" not in sys.argv:
        webbrowser.open("http://" + address + "/tasks")
    app.serve_forever()

