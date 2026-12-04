import http.server, pathlib, urllib.parse, urllib.request
DST = pathlib.Path(r"C:\Users\Chan-computer\Desktop\project\기타\2026-12-03-헬스앱\result\gemini")

ORIGINS = {"https://lh3.google.com", "https://lh3.googleusercontent.com"}  # 이 두 탭에서만 보냄

class H(http.server.BaseHTTPRequestHandler):
    def cors(self):
        self.send_header("Access-Control-Allow-Origin", self.headers.get("Origin"))
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Allow-Private-Network", "true")
    def do_OPTIONS(self):
        if self.headers.get("Origin") not in ORIGINS:
            self.send_error(403); return
        self.send_response(204); self.cors(); self.end_headers()
    def do_POST(self):
        if self.headers.get("Origin") not in ORIGINS:
            self.send_error(403); return
        name = urllib.parse.urlparse(self.path).path.strip("/")
        assert name.replace("_", "").isalnum()
        data = self.rfile.read(min(int(self.headers["Content-Length"]), 4096))
        url = urllib.parse.urlparse(data.decode().strip())
        if url.scheme != "https" or url.hostname != "lh3.googleusercontent.com":  # 이미지 CDN 주소만 받음
            self.send_error(400); return
        data = urllib.request.urlopen(urllib.request.Request(url.geturl(), headers={"User-Agent": "Mozilla/5.0"})).read(30_000_000)
        if data[1:4] != b"PNG":
            import io; from PIL import Image
            try: Image.open(io.BytesIO(data)).convert("RGB").save(DST / f"{name}.png")
            except Exception: open("last_bad.bin", "wb").write(data); raise
        else: (DST / f"{name}.png").write_bytes(data)
        self.send_response(200); self.cors(); self.end_headers(); self.wfile.write(f"ok {len(data)}".encode())

http.server.HTTPServer(("127.0.0.1", 8794), H).serve_forever()
