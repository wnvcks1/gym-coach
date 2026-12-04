import http.server, pathlib, urllib.parse, urllib.request
DST = pathlib.Path(r"C:\Users\Chan-computer\Desktop\project\기타\2026-12-03-헬스앱\result\gemini")

class H(http.server.BaseHTTPRequestHandler):
    def cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Allow-Private-Network", "true")
    def do_OPTIONS(self):
        self.send_response(204); self.cors(); self.end_headers()
    def do_POST(self):
        name = urllib.parse.urlparse(self.path).path.strip("/")
        assert name.replace("_", "").isalnum()
        data = self.rfile.read(int(self.headers["Content-Length"]))
        if data.startswith(b"https://"):
            data = urllib.request.urlopen(urllib.request.Request(data.decode().strip(), headers={"User-Agent": "Mozilla/5.0"})).read()
        if data[1:4] != b"PNG":
            import io; from PIL import Image
            try: Image.open(io.BytesIO(data)).convert("RGB").save(DST / f"{name}.png")
            except Exception: open("last_bad.bin", "wb").write(data); raise
        else: (DST / f"{name}.png").write_bytes(data)
        self.send_response(200); self.cors(); self.end_headers(); self.wfile.write(f"ok {len(data)}".encode())

http.server.HTTPServer(("127.0.0.1", 8794), H).serve_forever()
