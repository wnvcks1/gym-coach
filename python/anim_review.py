"""동작 그림 전체 보기 + 메모 받기 화면. `python -B anim_review.py` → http://127.0.0.1:8812/

메모는 쓰는 즉시 anim_review_draft.json, 제출하면 anim_review_done.json 에 저장됨.
"""
import json
import re
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DRAFT, DONE = HERE / "anim_review_draft.json", HERE / "anim_review_done.json"
PREV = HERE / "anim_review_2차.json"
RECENT = {"calf_raise_machine", "dumbbell_rdl", "stationary_bike", "doorway_chest_stretch", "overhead_triceps", "back_extension"}  # v45·v46
PORT = 8812


def const(html: str, name: str) -> dict:
    """index.html 의 `const 이름 = {...}` 를 읽음."""
    m = re.search(rf"const {name} = (?=\{{)", html)
    if not m:
        raise ValueError(f"index.html 에 {name} 없음")
    return json.JSONDecoder().raw_decode(html, m.end())[0]


def items() -> list[dict]:
    """앱에 지금 들어 있는 동작 그림 목록(이름·장수·묶음)."""
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    counts, lib = const(html, "ANIM_N"), const(html, "LIB")
    names = {}

    def walk(o, key=None):
        if isinstance(o, dict):
            nm = o.get("name_ko") or o.get("name") or o.get("ko")
            for k in (key, o.get("id")):
                if k in counts and isinstance(nm, str):
                    names.setdefault(k, nm)
            for k, v in o.items():
                walk(v, k)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(lib)
    cardio = {"treadmill", "elliptical", "stair_climber", "stationary_bike", "rowing_machine"}
    st = lib.get("stretches", {})
    out = [{"id": i, "n": n, "name": names.get(i, i), "file": (ROOT / f"img/anim/{i}-1.webp").stat().st_mtime_ns,
            "group": "유산소" if i in cardio else "스트레칭·준비운동" if i in st else "근력"} for i, n in counts.items()]
    return sorted(out, key=lambda x: (["근력", "유산소", "스트레칭·준비운동"].index(x["group"]), x["name"]))


def load(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


class H(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(ROOT), **k)

    def parse_request(self) -> bool:
        # 다른 사이트가 도메인을 이 주소로 돌려 메모를 읽거나 쓰는 것을 막음(DNS rebinding)
        if not super().parse_request():
            return False
        ok = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
        origin = self.headers.get("Origin")
        if self.headers.get("Host") in ok and (origin is None or origin.removeprefix("http://") in ok):
            return True
        self.send_error(403)
        return False

    def send(self, body: bytes, ctype: str, code: int = 200) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/":
            old, its = load(PREV)["memo"], items()
            if self.path != "/?all":  # 기본은 지난 메모를 받고 고친 것만
                its = [x | {"was": old[x["id"]], "group": "이번에 고친 동작" if x["id"] in RECENT else "앞서 고친 동작"}
                       for x in its if old.get(x["id"], "좋아").strip() != "좋아"]
                its.sort(key=lambda x: x["id"] not in RECENT)
            data = json.dumps({"items": its, "memo": load(DRAFT)}, ensure_ascii=False).replace("<", "\\u003c")
            self.send((HERE / "anim_review.html").read_text(encoding="utf-8").replace("/*DATA*/null", data).encode(), "text/html")
        elif re.fullmatch(r"/img/anim/[a-z_]+-\d+\.webp", path):
            super().do_GET()
        else:
            self.send_error(404)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        if self.path not in ("/save", "/submit") or self.headers.get("Content-Type") != "application/json" or n > 500_000:
            return self.send_error(400)
        ids = {x["id"] for x in items()} | {"_all"}
        memo = {k: v for k, v in json.loads(self.rfile.read(n)).items() if k in ids and isinstance(v, str) and v.strip()}
        DRAFT.write_text(json.dumps(memo, ensure_ascii=False, indent=1), encoding="utf-8")
        if self.path == "/submit":
            DONE.write_text(json.dumps({"at": time.strftime("%Y-%m-%d %H:%M:%S"), "memo": memo}, ensure_ascii=False, indent=1), encoding="utf-8")
        self.send(json.dumps({"ok": True, "n": len(memo)}).encode(), "application/json")

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()