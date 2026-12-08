#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""《园丁》批注中转服务（零依赖，仅标准库）

端点：
  GET  http://127.0.0.1:8642/          → 园丁.html（在线阅读入口）
  GET  http://127.0.0.1:8642/api/anns  → 当前批注 JSON
  POST http://127.0.0.1:8642/api/anns  → 保存批注（整组覆盖，写回 批注数据.json）

网页每次批注变动会自动 POST 过来；助手直接读 批注数据.json 即可获得 comment。
启动：python3 annotate_server.py        停止：Ctrl+C
"""
import json, os
from http.server import HTTPServer, SimpleHTTPRequestHandler

ROOT = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(ROOT, "批注数据.json")
PAGE = "园丁.html"
PORT = 8642


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    # 放开 CORS：file:// 打开的页面也能同步到本服务
    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.end_headers()

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/anns":
            data = []
            if os.path.exists(STORE):
                try:
                    data = json.load(open(STORE, encoding="utf-8"))
                except Exception:
                    data = []
            self._json(data)
            return
        if self.path == "/":
            self.path = "/" + PAGE
        super().do_GET()

    def do_POST(self):
        if self.path != "/api/anns":
            self.send_error(404)
            return
        try:
            n = int(self.headers.get("Content-Length") or 0)
            data = json.loads(self.rfile.read(n).decode("utf-8") or "[]")
            if not isinstance(data, list):
                raise ValueError("body 必须是数组")
            for a in data:
                if not isinstance(a, dict) or "id" not in a:
                    raise ValueError("批注项缺少 id")
            with open(STORE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            self._json({"ok": True, "count": len(data)})
        except Exception as e:
            self._json({"ok": False, "error": str(e)}, 400)


if __name__ == "__main__":
    addr = ("127.0.0.1", PORT)
    print(f"《园丁》批注中转已启动: http://{addr[0]}:{addr[1]}/")
    print(f"批注落盘位置: {STORE}")
    try:
        HTTPServer(addr, Handler).serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
