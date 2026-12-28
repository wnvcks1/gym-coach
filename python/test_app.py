"""헬스앱 자동 검사. 앱을 고친 뒤 올리기 전에 돌림(루트의 자동검사.bat).

창 없는 크롬으로 앱을 실제로 띄워 확인함. 진짜 폰 기록이나 백업 서버는 건드리지 않음(백업 서버는 가짜로 바꿔 끼움).

    python -X utf8 -B test_app.py            전부
    python -X utf8 -B test_app.py offline    이름에 offline 이 든 것만
"""
import json
import re
import sys
import tempfile
import threading
import traceback
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
WORDS = ROOT / "python" / "backup" / "공개하면-안-되는-말.txt"  # 한 줄에 하나. 이 파일도 git 에 안 올라감
NET = {"down": False, "ver": None, "hits": 0}


class Server(SimpleHTTPRequestHandler):
    """앱 폴더를 그대로 내줌. down 이면 끊긴 인터넷, ver 이면 새 버전이 올라간 상황을 흉내 냄."""

    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(ROOT), **k)

    def do_GET(self):
        path = self.path.split("?")[0]
        if NET["down"]:
            self.connection.close()
            return
        if path.startswith(("/python", "/result")):
            self.send_error(404)
            return
        NET["hits"] += path.startswith(("/img", "/voice"))
        if path == "/sw.js" and NET["ver"]:
            b = re.sub(r"VERSION = 'v\d+'", f"VERSION = '{NET['ver']}'", (ROOT / "sw.js").read_text(encoding="utf-8")).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
            return
        super().do_GET()

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *a):
        pass


class FakeBackup:
    """백업 서버 흉내. 실제 서버의 권한은 backup.sql 이 맡음."""

    def __init__(self):
        self.items, self.role, self.puts = {}, None, 0

    def __call__(self, route):
        fn, body = route.request.url.rsplit("/", 1)[1], json.loads(route.request.post_data or "{}")
        if fn == "gym_pair_request":
            return route.fulfill(json="123456")
        if fn == "gym_role":
            return route.fulfill(json=self.role)
        if not self.role:
            return route.fulfill(status=401, json={})
        if fn == "gym_put":
            self.puts += len(body["p_items"])
            for x in body["p_items"]:
                self.items[x["kind"], x["id"]] = x["data"]
            return route.fulfill(json=len(body["p_items"]))
        return route.fulfill(json=[{"kind": k, "id": i, "data": d} for (k, i), d in self.items.items()])


def log_entry(n: int) -> dict:
    return {"id": f"s{n}", "ts": 1765000000000 + n * 86400000, "day": "upperA", "secs": 3600,
            "items": [{"kind": "lift", "id": "leg_press", "name": "레그 프레스", "kg": 40, "reps": 12, "sets": 3}]}


def open_app(ctx, base: str, now: str | None = None, store: dict | None = None, srv: FakeBackup | None = None) -> Page:
    """앱을 엶.

    Args:
        ctx: 브라우저 컨텍스트
        base: 앱 주소
        now: 흉내 낼 날짜
        store: 미리 넣을 localStorage 값
        srv: 가짜 백업 서버

    Returns:
        열린 페이지
    """
    pg = ctx.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.route("**/rest/v1/rpc/*", srv or FakeBackup())
    if now:
        pg.clock.set_fixed_time(now)
    if store:
        pg.goto(base + "manifest.webmanifest")
        pg.evaluate("s => Object.entries(s).forEach(([k, v]) => localStorage.setItem(k, JSON.stringify(v)))", store)
    pg.goto(base)
    pg.wait_for_function("document.getElementById('gymToday').textContent.length > 0")
    return pg


def start_lift(pg: Page, mid: str) -> None:
    """운동을 시작하고 그 종목 안내 화면으로 감"""
    pg.click("#startBtn")
    pg.evaluate("id => { S.i = S.steps.findIndex(x => x.id === id); enterIntro(); }", mid)


def test_schedule(ctx, base):
    """1. 날짜가 지나도 월·화·목·토 일정이 나오고 휴관일은 빠짐"""
    pg = open_app(ctx, base, "2027-01-04T09:00:00")
    week = pg.eval_on_selector_all("#weekList .wk", "r => r.map(x => x.innerText.replace(/\\s+/g, ' ').trim())")
    assert week == ["1/4 월 상체A", "1/5 화 하체A", "1/6 수 휴식", "1/7 목 상체B", "1/8 금 휴식", "1/9 토 하체B", "1/10 일 휴관"], week
    got = pg.evaluate("""() => { const o = {}; for (let d = new Date(2026, 11, 7); d <= new Date(2026, 11, 31); d.setDate(d.getDate() + 1))
        if (plannedDay(d)) o[ymd(d)] = plannedDay(d); return o; }""")
    days = ["07", "08", "10", "12", "14", "15", "17", "19", "21", "22", "24", "26", "28", "29", "31"]
    want = {f"2026-12-{d}": ["upperA", "lowerA", "upperB", "lowerB"][i % 4] for i, d in enumerate(days)}
    assert got == want, got  # 12월에 쓰던 일정과 같음
    got = pg.evaluate("[plannedDay(new Date(2027, 1, 6)) || '', gymHours(new Date(2027, 0, 1)), gymHours(new Date(2027, 0, 3))]")
    assert got == ["", None, "10:00~17:50"], got
    assert not pg.errors, pg.errors


def test_logs_kept(ctx, base):
    """2. 기록은 개수 제한 없이 남고, 저장에 실패하면 알려 줌"""
    pg = open_app(ctx, base, store={"gym.logs": [log_entry(n) for n in range(100, 0, -1)]})
    pg.evaluate("e => Store.addLog(e)", log_entry(101))
    logs = pg.evaluate("Store.listLogs()")
    assert len(logs) == 101 and logs[0]["id"] == "s101" and logs[-1]["id"] == "s1"
    pg.evaluate("() => { Storage.prototype.setItem = () => { throw new Error('full'); }; }")
    pg.evaluate("e => Store.addLog(e)", log_entry(102))
    assert "저장 실패" in pg.inner_text("#toast")


def test_backup(ctx, base):
    """2·3. 승인 전엔 아무것도 안 올라가고, 승인 뒤 기록·무게·메모가 올라가며, 새 폰에서 그대로 살아남"""
    srv = FakeBackup()
    prof = {"nextIdx": 2, "machines": {"leg_press": {"work": 47, "memo": "시험 메모"}}}
    pg = open_app(ctx, base, store={"gym.profile": prof, "gym.logs": [log_entry(2), log_entry(1)]}, srv=srv)
    pg.click("#bkOn")
    pg.wait_for_function("document.getElementById('bkLine').textContent.includes('123456')")
    pg.wait_for_timeout(4500)
    assert not srv.items
    srv.role = "phone"
    pg.wait_for_function("document.getElementById('bkLine').textContent.includes('백업 켜짐 · 마지막')", timeout=15000)
    assert set(srv.items) == {("profile", "me"), ("log", "s1"), ("log", "s2")}, srv.items
    assert srv.items["profile", "me"]["machines"]["leg_press"] == {"work": 47, "memo": "시험 메모"}
    n = srv.puts
    pg.evaluate("Backup.sync()")
    assert srv.puts == n  # 안 바뀐 것은 다시 안 올림
    pg.evaluate("e => Store.addLog(e)", log_entry(3))
    pg.wait_for_timeout(2500)
    assert ("log", "s3") in srv.items

    # 새 폰: 빈 값이 백업을 덮지 않고, 승인되면 저절로 돌아옴
    c2 = ctx.browser.new_context()
    p2 = open_app(c2, base, srv=srv)
    p2.click("#bkOn")
    p2.wait_for_function("document.getElementById('bkLine').textContent.includes('마지막')", timeout=15000)
    assert p2.evaluate("[workKg('leg_press').kg, machineOf('leg_press').memo]") == [47, "시험 메모"]
    assert [x["id"] for x in p2.evaluate("Store.listLogs()")] == ["s3", "s2", "s1"]
    # 다시 불러와도 두 번 쌓이지 않고, 바꾸기 전 값은 남겨 둠
    p2.evaluate("() => { Store.profile.machines.leg_press.work = 5; }")
    assert p2.evaluate("Backup.pull(true)") == 0
    assert p2.evaluate("[workKg('leg_press').kg, lsGet('gym.profile.prev').machines.leg_press.work]") == [47, 5]
    # 연결이 끊기면 폰 기록은 그대로 두고 알려 줌
    srv.role = None
    p2.evaluate("() => { Store.profile.machines.leg_press.work = 50; Store.save(); }")
    p2.wait_for_function("document.getElementById('bkLine').textContent.includes('끊겼어요')")
    assert len(p2.evaluate("Store.listLogs()")) == 3 and not p2.errors, p2.errors
    c2.close()


def test_private(ctx, base):
    """3. 공개되는 파일에 개인 메모·헬스장 이름이 없음"""
    assert WORDS.exists(), f"막을 말 목록이 없음: {WORDS}"
    words = [w for w in WORDS.read_text(encoding="utf-8").split("\n") if w.strip()]
    files = [ROOT / f for f in ("index.html", "sw.js", "media.json", "manifest.webmanifest", ".gitignore", "python/src/artifact.html", "voice/map.json")]
    files += [*(ROOT / "python").glob("*.py"), *(ROOT / "python").glob("*.js"), *(ROOT / "python").glob("*.sql"), *ROOT.glob("*.bat")]
    hit = [(f.name, i) for f in files for i, w in enumerate(words, 1) if w.strip() in f.read_text(encoding="utf-8")]
    assert not hit, f"(파일, 목록의 몇 번째 줄): {hit}"


def test_memo(ctx, base):
    """3. 메모는 머신·무게 화면에서 적고, 운동 안내 화면에 나옴"""
    pg = open_app(ctx, base, store={"gym.profile": {"nextIdx": 0, "machines": {"lat_pulldown": {"work": 25}}}})
    pg.click("#openMachines")
    pg.evaluate("openEditor('lat_pulldown')")
    pg.fill("#edMemo", "손잡이 넓게")
    pg.click("#edSave")
    pg.evaluate("show('home')")
    start_lift(pg, "lat_pulldown")
    assert "손잡이 넓게" in pg.inner_text("#kgNote") and pg.input_value("#kgIn") == "25"


def test_last_weight(ctx, base):
    """5. 안내 화면에는 늘 내가 마지막에 적은 무게가 나옴(운동 중 앱이 다시 열려도)"""
    pg = open_app(ctx, base, store={"gym.profile": {"nextIdx": 0, "machines": {"lat_pulldown": {"max": 25, "work": 32}}}})
    start_lift(pg, "lat_pulldown")
    assert pg.input_value("#kgIn") == "32"
    pg.fill("#kgIn", "37.5")
    pg.press("#kgIn", "Enter")
    pg.reload()
    pg.wait_for_selector("#kgIn", state="visible")
    assert pg.input_value("#kgIn") == "37.5", pg.input_value("#kgIn")
    assert not pg.errors, pg.errors


def test_no_auto_weight(ctx, base):
    """6. 느낌을 뭘 골라도, 횟수가 많든 적든 무게는 안 바뀜"""
    pg = open_app(ctx, base, store={"gym.profile": {"nextIdx": 0, "machines": {"lat_pulldown": {"max": 25, "work": 25}}}})
    start_lift(pg, "lat_pulldown")
    for feel in ("easy", "ok", "hard"):
        for reps in (3, 12):
            pg.evaluate("r => { S.i = S.steps.findIndex(x => x.id === 'lat_pulldown'); S.mode = 'feel'; S.repDone = r; render(); }", reps)
            pg.click(f"[data-feel={feel}]")
            got = pg.evaluate("[Store.profile.machines.lat_pulldown, S.results[S.steps.findIndex(x => x.id === 'lat_pulldown')].feel]")
            assert got == [{"max": 25, "work": 25}, feel], got
    assert not pg.errors, pg.errors


def test_offline(ctx, base):
    """7. 그림·음성이 전부 폰에 저장되고, 앱이 업데이트된 뒤 인터넷이 끊겨도 다 나옴"""
    want = json.loads((ROOT / "media.json").read_text(encoding="utf-8"))
    anim_n = json.loads(re.search(r"const ANIM_N = (\{.*?\});", (ROOT / "index.html").read_text(encoding="utf-8")).group(1))
    assert len(anim_n) == 57, len(anim_n)
    missing = [f"{i}-{n}" for i, c in anim_n.items() for n in range(1, c + 1) if f"img/anim/{i}-{n}.webp" not in want]
    assert not missing, missing[:3]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        c = ctx.browser.browser_type.launch_persistent_context(d, channel="chrome", headless=True, viewport={"width": 360, "height": 740})
        try:
            pg = open_app(c, base)
            pg.wait_for_function("document.getElementById('mdLine').textContent.includes('저장됨')", timeout=120000)
            NET["ver"], NET["hits"] = "v999", 0
            pg.evaluate("async () => { await (await navigator.serviceWorker.ready).update(); }")
            for _ in range(40):
                pg.wait_for_timeout(500)
                try:
                    keys = sorted(pg.evaluate("caches.keys()"))
                except PlaywrightError:  # 새 버전이 깔리면 앱이 스스로 새로 고침
                    continue
                if keys == ["gym-media", "gym-v999"]:
                    break
            assert keys == ["gym-media", "gym-v999"], keys
            pg.wait_for_timeout(1500)
            pg.goto(base)
            pg.wait_for_timeout(1500)
            assert NET["hits"] == 0, f"업데이트 뒤 그림·음성을 {NET['hits']}번 다시 받음"
            NET["down"] = True
            pg.goto(base)
            pg.wait_for_function("document.getElementById('gymToday').textContent.length > 0")
            bad = pg.evaluate("""async (ps) => { const bad = []; for (const p of ps) {
                const ok = await fetch(p).then(async (r) => r.ok && (await r.arrayBuffer()).byteLength > 0).catch(() => false); if (!ok) bad.push(p); } return bad; }""", list(want))
            assert not bad, (len(bad), bad[:3])
            shown = pg.evaluate("""async () => { const i = new Image(); i.src = 'img/anim/lat_pulldown-1.webp'; await i.decode();
                const a = new Audio('voice/' + Object.values(await (await fetch('voice/map.json')).json())[0]); a.muted = true; await a.play();
                return [i.naturalWidth > 0, a.duration > 0]; }""")
            assert shown == [True, True], shown
        finally:
            NET.update(down=False, ver=None)
            c.close()


def main() -> int:
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Server)
    srv.handle_error = lambda *a: None  # 화면을 닫을 때 받던 파일이 끊기는 것은 정상
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base, fails = f"http://127.0.0.1:{srv.server_port}/", 0
    with sync_playwright() as p:
        br = p.chromium.launch(channel="chrome", headless=True)
        for name, fn in [(k, v) for k, v in globals().items() if k.startswith("test_") and (len(sys.argv) < 2 or sys.argv[1] in k)]:
            ctx = br.new_context(viewport={"width": 360, "height": 740}, service_workers="block")
            try:
                fn(ctx, base)
                print("통과 ", fn.__doc__, flush=True)
            except Exception:
                fails += 1
                print("실패 ", fn.__doc__, flush=True)
                traceback.print_exc()
            ctx.close()
        br.close()
    print("전부 통과" if not fails else f"실패 {fails}개. 고치기 전에는 올리지 말 것")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
