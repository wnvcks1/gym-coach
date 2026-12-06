import http.server, pathlib, urllib.parse, urllib.request
import os
DST = pathlib.Path(os.environ.get("GEM_DST") or r"C:\Users\Chan-computer\Desktop\project\기타\2026-12-03-헬스앱\result\gemini")  # 동작 그림은 GEM_DST=result/gemini_anim

ORIGINS = {"https://lh3.google.com", "https://lh3.googleusercontent.com", "https://work.fife.usercontent.google.com"}  # 이 두 탭에서만 보냄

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
        assert name.replace("_", "").replace("-", "").isalnum()
        data = self.rfile.read(min(int(self.headers["Content-Length"]), 30_000_000))
        # 이미지 바이트를 직접 보낸 경우(브라우저에서 받은 것) 그대로 저장. 최종 주소는 파이썬에서 403 이라(2026-12-07)
        if not (data[1:4] == b"PNG" or data[:4] == b"RIFF" or data[:2] == bytes([255, 216])):
            url = urllib.parse.urlparse(data[:4096].decode().strip())
            if url.scheme != "https" or url.hostname != "lh3.googleusercontent.com":  # 이미지 CDN 주소만 받음
                self.send_error(400); return
            data = urllib.request.urlopen(urllib.request.Request(url.geturl(), headers={"User-Agent": "Mozilla/5.0"}), timeout=60).read(30_000_000)
        if data[1:4] != b"PNG":
            import io; from PIL import Image
            try: Image.open(io.BytesIO(data)).convert("RGB").save(DST / f"{name}.png")
            except Exception: open("last_bad.bin", "wb").write(data); raise
        else: (DST / f"{name}.png").write_bytes(data)
        self.send_response(200); self.cors(); self.end_headers(); self.wfile.write(f"ok {len(data)}".encode())

http.server.ThreadingHTTPServer(("127.0.0.1", 8794), H).serve_forever()
