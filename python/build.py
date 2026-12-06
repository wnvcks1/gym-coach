"""헬스 코치 Artifact HTML 을 설치형 웹앱(PWA)용 index.html 로 바꿈.

claude.ai 전용 기능(db·assets)이 없어도 돌도록 사진 저장을 폰 안(localStorage)으로 돌리고,
매니페스트·서비스워커·아이콘을 연결함.

사용: python build.py <artifact.html>
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

HEAD_ADD = """<link rel="manifest" href="manifest.webmanifest">
<meta name="theme-color" content="#0d1116">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<link rel="icon" href="icons/icon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="icons/icon-192.png">
"""

# (찾을 문자열, 바꿀 문자열). 원본이 바뀌어 못 찾으면 바로 멈춤
PATCHES = [
    # 매니페스트 링크는 <head> 안에 있어야 안드로이드 크롬이 '설치'를 허용함 (Artifact 원본은 제목이 body 안)
    ("</head><body>", HEAD_ADD + "</head><body>"),
    # 사진: claude 서버 대신 폰 저장소. 'local:<id>' 는 localStorage 의 data URL
    ("""  if (assetId && /^[0-9a-f]{32}$/.test(assetId)) {""",
     """  if (assetId && assetId.startsWith('local:')) {
    const data = localStorage.getItem('gym.photo.' + assetId.slice(6));
    if (data) { const img = document.createElement('img'); img.alt = ''; img.src = data; box.appendChild(img); }
    else box.textContent = empty;
  } else if (assetId && /^[0-9a-f]{32}$/.test(assetId)) {"""),
    ("const k = Math.min(1, 1280 / Math.max(img.width, img.height));",
     "const k = Math.min(1, (Store.assets ? 1280 : 720) / Math.max(img.width, img.height));"),
    ("""  if (!Store.assets) { toast('사진 저장은 claude.ai 에서 로그인한 상태로 열었을 때만 됩니다'); return; }
  try {""",
     """  if (!Store.assets) {
    try {
      const blob = await shrink(f);
      const data = await new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result); r.onerror = rej; r.readAsDataURL(blob); });
      localStorage.setItem('gym.photo.' + editId, data);
      const m = Object.assign({}, machineOf(editId)); m.photo = 'local:' + editId;
      Store.profile.machines[editId] = m; await Store.save();
      fillPhoto($('edPhoto'), m.photo, '사진 없음'); toast('사진 저장됨');
    } catch (err) { log.warn('photo', err); toast('사진 저장 실패: 폰 저장 공간을 확인해 주세요'); }
    return;
  }
  try {"""),
    # 화면이 꽉 차면 사진 칸이 0 높이로 줄어드는 문제: 줄어들지 않게
    (".photo{width:100%;aspect-ratio:4/3;", ".photo{flex:none;width:100%;aspect-ratio:4/3;"),
    # 바닥 동작은 매트, 벽 동작은 등 뒤 벽을 그림
    ("    } else el.prop.style.display = 'none';",
     """    } else if (prop === 'mat') {
      el.prop.setAttribute('x1', 15); el.prop.setAttribute('x2', 185); el.prop.setAttribute('y1', 139); el.prop.setAttribute('y2', 139);
      el.prop.style.stroke = 'var(--rest)'; el.prop.style.strokeWidth = '6'; el.prop.style.opacity = '.55';
      el.prop.style.display = '';
    } else if (prop === 'wallBack') {
      const x = Math.min(...[H, Sh, ...arms.flat(), ...legs.flat()].map((q) => q[0])) - 7;
      el.prop.setAttribute('x1', x.toFixed(1)); el.prop.setAttribute('x2', x.toFixed(1)); el.prop.setAttribute('y1', 10); el.prop.setAttribute('y2', 142);
      el.prop.style.display = '';
    } else el.prop.style.display = 'none';"""),
    # 카운트다운: 삐 소리 대신 "삼, 이, 일, 시작" 음성. 세트 이름 말할 1.5초를 앞에 둠
    ("S.mode = 'ready'; S.t0 = Date.now(); S.dur = 3000;", "S.mode = 'ready'; S.t0 = Date.now(); S.dur = 4500;"),
    # 다음 동작은 자동으로 시작하지 않고, 안내 뒤 시작 버튼을 기다림(자세 잡을 시간)
    ("  const prev = cur();\n  S.i++;\n  if (S.i >= S.steps.length) return finishSession();\n  const st = cur();\n  if (auto && prev.kind === 'stretch' && st.kind === 'stretch' && prev.phase === st.phase) {\n    S.set = 1;\n    Voice.say('다음, ' + st.name + (st.mode === 'hold' ? ' ' + st.n + '초' : ' ' + st.n + '회'), { flush: true });\n    S.mode = 'ready'; S.t0 = Date.now() + 1500; S.dur = 3000; S.lastTick = -1;\n    render();\n    return;\n  }\n  enterIntro();",
     '  S.i++;\n  if (S.i >= S.steps.length) return finishSession();\n  enterIntro();'),
    ("Voice.say(setLabel(st, S.set) + ' 시작', { flush: true });", "Voice.say(setLabel(st, S.set), { flush: true });"),
    ("""    const sec = Math.floor(el / 1000);
    if (sec !== S.lastTick) { S.lastTick = sec; if (sec > 0 && sec < 3) beep(660, 90); }
    if (el >= S.dur) return enterWork();
    $('bigNum').textContent = String(3 - Math.floor(el / 1000));""",
     """    const rem = (S.dur - el) / 1000, left = Math.max(1, Math.ceil(Math.min(rem, 3)));
    if (el >= S.dur) return enterWork();
    if (rem <= 3 && left !== S.lastTick) { S.lastTick = left; Voice.say(['', '일', '이', '삼'][left], { flush: true }); }
    $('bigNum').textContent = String(left);"""),
    ("  beep(1046, 180);\n  render();", "  Voice.say('시작', { flush: true });\n  render();"),
    # '시작'을 다 말한 뒤 '하나'가 나오게 0.7초 뒤부터 셈
    ("S.mode = 'work'; S.t0 = Date.now(); S.lastTick = -1;", "S.mode = 'work'; S.t0 = Date.now() + 700; S.lastTick = -1;"),
    ("    if (left <= 3 && left >= 1) beep(left === 1 ? 990 : 740, 120);\n", ""),
    # 종목 안내 음성에 호흡 타이밍 추가
    ("  Voice.say(speech, { flush: !quiet });\n  render();",
     """  if (d && d.breathing) { const k = speech.search(/(준비되면 )?시작을 눌러 주세요\\.$/); if (k >= 0) speech = speech.slice(0, k) + '호흡. ' + d.breathing + ' ' + speech.slice(k); }
  Voice.say(speech, { flush: !quiet });
  render();"""),
    # 미리 녹음한 Ava 목소리(voice/, make_voice.py). 문장의 모든 조각이 있으면 녹음, 아니면 폰 기본 목소리
    ("/* 삐 소리: 휴식 3·2·1 */",
     """const Clips = {
  map: null, cur: null, q: [],
  load() {
    fetch('voice/map.json').then((r) => r.json()).then((m) => {
      this.map = m;
      // 오프라인용 캐시 채우기: 하나씩 차례로 받아 첫 화면을 느리게 하지 않음
      Object.values(m).reduce((p, f) => p.then(() => fetch('voice/' + f).catch(() => {})), Promise.resolve());
    }).catch(() => {});
  },
  /** @param {string} text */
  segs(text) { return text.split(/[.,!?]/).map((s) => s.trim()).filter(Boolean); },
  /**
   * @param {string} text
   * @param {{flush?: boolean}} opt
   * @returns {boolean} 녹음으로 처리했는지
   */
  play(text, opt) {
    if (!this.map) return false;
    const files = this.segs(text).map((s) => this.map[s]);
    if (!files.length || files.some((f) => !f)) return false;
    if (opt.flush) this.stop();
    this.q.push(...files);
    if (!this.cur) this.next();
    return true;
  },
  next() {
    const f = this.q.shift();
    if (!f) { this.cur = null; return; }
    const a = new Audio('voice/' + f);
    a.playbackRate = Store.profile.rate || 1;
    this.cur = a;
    a.onended = a.onerror = () => this.next();
    a.play().catch(() => { if (this.cur === a) this.next(); });  // 끊긴 재생의 늦은 실패가 다음 조각을 또 틀어 겹치던 것 차단
  },
  stop() { this.q = []; if (this.cur) { this.cur.onended = this.cur.onerror = null; this.cur.pause(); this.cur = null; } },
};

/* 삐 소리: 휴식 3·2·1 */"""),
    ("  init() {\n    const pick = () => {", "  init() {\n    Clips.load();\n    const pick = () => {"),
    ("  say(text, opt = {}) {\n    const rate = Store.profile.rate || 1;",
     "  say(text, opt = {}) {\n    if (opt.flush) Clips.stop();\n    if (Clips.play(text, opt)) { if (opt.flush) try { this.synth?.cancel(); } catch (_) {} return; }\n    const rate = Store.profile.rate || 1;"),
    ("  stop() { try { this.synth?.cancel(); }", "  stop() { Clips.stop(); try { this.synth?.cancel(); }"),
    # 종료 버튼: 완료 화면 없이 기록만 저장하고 바로 처음 화면으로
    ("  finishSession();\n});", "  finishSession(); show('home'); renderHome();\n});"),
    # 녹음 없는 문장을 폰 목소리로 읽을 땐 앞 녹음을 끊음(두 목소리 겹침 방지)
    ("    const rate = Store.profile.rate || 1;\n    if (this.synth && (this.ko || !this.tts)) {",
     "    Clips.stop();\n    const rate = Store.profile.rate || 1;\n    if (this.synth && (this.ko || !this.tts)) {"),
    # 목소리 속도 기본 1.2 (기존 저장값도 한 번만 1.2로 올림, 이후 설정에서 바꾼 값은 유지)
    ("    if (!window.claude?.use) return;", "    if (!this.profile.r12) { this.profile.rate = 1.2; this.profile.r12 = 1; this.cacheLocal(); }\n    if (!window.claude?.use) return;"),
    ("snap.data());\n", "snap.data());\n      if (!this.profile.r12) { this.profile.rate = 1.2; this.profile.r12 = 1; }\n"),
    # 멈췄다 다시 시작할 때 '계속' 음성 안 냄
    ("S.pausedAt = 0; Voice.say('계속', { flush: true }); }", 'S.pausedAt = 0; }'),
    # 그림(img/anim 동작 그림 또는 img/<id>.jpg)이 있으면 안내 화면에 졸라맨·기구 사진 대신 보여줌
    ("    $('introPhoto').hidden = isStretch;\n    $('introAnimBox').hidden = !(isStretch && d.anim);\n    Anim.set('introAnim', isStretch ? d.anim : null, 'introAnimPh');\n    Anim.set('stageAnim', null);\n    if (!isStretch) fillPhoto($('introPhoto'), machineOf(st.id).photo, '사진 없음 · 머신·무게에서 추가');",
     "    const ek = ANIM.has(st.id), sp = isStretch && (ek || st.id in IMG);\n    $('introPhoto').hidden = isStretch && !sp;\n    $('introAnimBox').hidden = !(isStretch && d.anim) || sp;\n    Anim.set('introAnim', isStretch && !sp ? d.anim : null, 'introAnimPh');\n    Anim.set('stageAnim', null);\n    if (ek) fillAnim($('introPhoto'), st.id, true);\n    else if (!isStretch || sp) fillPhoto($('introPhoto'), sp ? 'img:' + st.id : machineOf(st.id).photo, '사진 없음 · 머신·무게에서 추가');"),
    # 동작 그림 2장(시작·끝 자세)을 겹쳐 보여주는 자리와 모양
    ('aria-label="스트레칭 동작"></svg>\n      <p class="sub" id="stageTop">',
     'aria-label="스트레칭 동작"></svg>\n      <div class="photo ek" id="stageEk" hidden style="width:min(60vw,240px)"></div>\n      <p class="sub" id="stageTop">'),
    (".photo img{width:100%;height:100%;object-fit:cover}",
     ".photo img{width:100%;height:100%;object-fit:cover}\n.ek{position:relative;background:#fff}\n.ek img{position:absolute;inset:0;object-fit:contain}\n.ek .ek2{opacity:0;transition:opacity .12s linear}\n.ek .ek2.loop{transition:none;animation:ek 3.6s ease-in-out infinite}\n@keyframes ek{0%,22%{opacity:0}42%,64%{opacity:1}86%,100%{opacity:0}}"),
    ("function fillPhoto(box, assetId, empty) {\n  box.textContent = '';",
     "function fillPhoto(box, assetId, empty) {\n  box.textContent = ''; box.classList.remove('ek');"),
    # 세트 중 화면: 동작 그림이 있으면 졸라맨 대신 보여주고, 박자에 맞춰 시작↔끝 자세를 오감
    ("  Anim.set('stageAnim', sd && sd.anim ? sd.anim : null);\n  $('stageView').classList.toggle('has-anim', !!(sd && sd.anim));",
     "  const ek = ANIM.has(st.id);\n  $('stageEk').hidden = !ek;\n  if (ek && $('stageEk').dataset.id !== st.id) { fillAnim($('stageEk'), st.id, st.kind === 'cardio'); $('stageEk').dataset.id = st.id; }\n  ekPose(S.mode === 'work' && (st.hold || st.mode === 'hold') ? 1 : 0);\n  Anim.set('stageAnim', !ek && sd && sd.anim ? sd.anim : null);\n  $('stageView').classList.toggle('has-anim', ek || !!(sd && sd.anim));"),
    ("const t = d.tempo, tot = t[0] + t[1] + t[2], pos = frac * tot;",
     "const t = d.tempo, tot = t[0] + t[1] + t[2], pos = frac * tot;\n        ekPose(pos < t[0] ? pos / t[0] : pos < t[0] + t[1] ? 1 : 1 - (pos - t[0] - t[1]) / t[2]);"),
    ("      }\n    } else if (st.kind === 'stretch' || st.hold) {",
     "      } else ekPose(frac < 0.5 ? frac * 2 : 2 - frac * 2);\n    } else if (st.kind === 'stretch' || st.hold) {"),
    ("</script>\n\n</body></html>",
     """if ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js').catch(() => {});
</script>

</body></html>"""),
]


def build(src: Path) -> str:
    """원본 HTML 에 패치를 적용함.

    Args:
        src: claude.ai Artifact 에서 받은 HTML 경로

    Returns:
        패치된 HTML
    """
    html = src.read_text(encoding="utf-8")
    for old, new in PATCHES:
        if html.count(old) != 1:
            raise SystemExit(f"패치 위치를 정확히 1곳에서 못 찾음: {old[:60]!r}")
        html = html.replace(old, new)
    return apply_photos(apply_breathing(html))


ANIM_JS = """/**
 * 동작 그림 2장(시작·끝 자세)을 겹쳐 넣음. loop 면 CSS 로 계속 오가고, 아니면 ekPose 가 박자에 맞춤.
 * @param {HTMLElement} box
 * @param {string} id
 * @param {boolean} loop
 */
function fillAnim(box, id, loop) {
  box.textContent = ''; box.classList.add('ek');
  for (const n of [1, 2]) {
    const i = document.createElement('img');
    i.alt = n === 1 ? '동작 그림' : ''; i.src = 'img/anim/' + id + '-' + n + '.webp';
    if (n === 2) i.className = 'ek2' + (loop ? ' loop' : '');
    box.appendChild(i);
  }
  if (loop && !ANIM_AI.has(id)) {
    const c = document.createElement('small');
    c.textContent = '그림: Everkinetic · CC BY-SA 4.0';
    c.style.cssText = 'position:absolute;right:8px;bottom:4px;font-size:9px;color:#666';
    box.appendChild(c);
  }
}
/**
 * 세트 중 그림 자세. 0=시작 자세, 1=끝 자세.
 * @param {number} f
 */
function ekPose(f) { const b = document.querySelector('#stageEk .ek2'); if (b) b.style.opacity = Math.max(0, Math.min(1, f)).toFixed(2); }
"""


def apply_photos(html: str) -> str:
    """내 사진이 없는 종목에 img/<id>.jpg(위키미디어 자유 라이선스)를 기본 사진으로 붙임.

    Args:
        html: 패치된 HTML

    Returns:
        기본 사진이 연결된 HTML
    """
    cred = json.loads((Path(__file__).parent / "img_credits.json").read_text(encoding="utf-8"))
    root = Path(__file__).resolve().parent.parent
    # Gemini 로 새로 만든 사진(result/gemini)은 출처 표기 없음, 나머지는 위키미디어 출처
    ai = {f.stem for f in (root / "result" / "gemini").glob("*.png")}
    img = {f.stem: "" if f.stem in ai else f"{cred[f.stem]['a']} · {cred[f.stem]['l']}" for f in (root / "img").glob("*.jpg")}
    anim = sorted(f.name[:-7] for f in (root / "img" / "anim").glob("*-1.webp"))  # make_anim.py·make_gemini_anim.py 결과
    anim_ai = sorted({f.name.rsplit("-", 1)[0] for f in (root / "result" / "gemini_anim").glob("*.png")})  # 출처 표기 없음
    reps = [
        ("function machineOf(id) { return Store.profile.machines[id] || (LIB.seed && LIB.seed[id]) || {}; }",
         "const IMG = " + json.dumps(img, ensure_ascii=False) + ";\n"
         "const ANIM = new Set(" + json.dumps(anim) + ");\n"
         "const ANIM_AI = new Set(" + json.dumps(anim_ai) + ");\n" + ANIM_JS +
         "function machineOf(id) { const m = Store.profile.machines[id] || (LIB.seed && LIB.seed[id]) || {};"
         " return m.photo || !(id in IMG) ? m : Object.assign({}, m, { photo: 'img:' + id }); }"),
        ("  if (assetId && assetId.startsWith('local:')) {",
         """  if (assetId && assetId.startsWith('img:')) {
    const id = assetId.slice(4), img = document.createElement('img');
    img.alt = ''; img.src = 'img/' + id + '.jpg'; img.onerror = () => { box.textContent = empty; };
    box.appendChild(img);
    if (!box.classList.contains('thumb') && IMG[id]) {
      const c = document.createElement('small');
      c.textContent = '사진: ' + IMG[id] + ' · Wikimedia Commons';
      c.style.cssText = 'position:absolute;left:8px;right:8px;bottom:4px;font-size:9px;color:#fff;opacity:.75;text-shadow:0 0 3px #000;text-align:right';
      box.style.position = 'relative'; box.appendChild(c);
    }
  } else if (assetId && assetId.startsWith('local:')) {"""),
    ]
    for old, new in reps:
        if html.count(old) != 1:
            raise SystemExit(f"사진 패치 위치를 못 찾음: {old[:60]!r}")
        html = html.replace(old, new)
    return html


def apply_breathing(html: str) -> str:
    """breathing.json 의 호흡 문구·반복 중 화면 문구(cueUp/cueDown)를 LIB 에 덮어씀.

    Args:
        html: 패치된 HTML

    Returns:
        LIB 가 갱신된 HTML
    """
    m = re.search(r"const LIB = (\{.*?\});\n", html, re.S)
    if not m:
        raise SystemExit("LIB 를 못 찾음")
    lib = json.loads(m.group(1))
    over = json.loads((Path(__file__).parent / "breathing.json").read_text(encoding="utf-8"))
    for k, v in over["exercises"].items():
        lib["exercises"][k].update(v)  # 키가 없으면 KeyError 로 바로 멈춤
    for k, s in lib["stretches"].items():
        s["breathing"] = over["stretches"]["_hold"] if s["mode"] == "hold" else over["stretches"][k]
        s.setdefault("anim", STRETCH_ANIM.get(k))
        if k in STRETCH_CUE:
            s["cue"] = STRETCH_CUE[k]
    html = html[: m.start(1)] + json.dumps(lib, ensure_ascii=False) + html[m.end(1):]
    # 스트레칭 빈칸 채우기: 막대 인형 동작 13개를 ANIMS 끝에 추가
    anchor = "};\nconst SEG = "
    if html.count(anchor) != 1:
        raise SystemExit("ANIMS 끝을 못 찾음")
    extra = (Path(__file__).parent / "anims.js").read_text(encoding="utf-8")
    return html.replace(anchor, extra + anchor)


# 바닥·벽 동작은 어디서 어떻게 하는지 먼저 말해 줌 (Chan: 기구가 안 보여 감이 안 옴)
STRETCH_CUE = {
    "glute_bridge": "매트에 등을 대고 누워 무릎을 세우세요. 엉덩이를 들어 1초 멈추세요.",
    "figure_four_glute": "매트에 누워 한쪽 발목을 반대 무릎 위에 올리세요. 아래 다리를 가슴 쪽으로 당기세요.",
    "thoracic_rotation": "매트에 옆으로 누워 무릎을 굽히세요. 위쪽 팔을 반대편으로 여세요.",
    "pushup_plus": "매트에서 엎드려 팔을 펴세요. 무릎을 대도 됩니다. 끝에서 등을 한 번 더 미세요.",
    "butterfly_adductor": "매트에 앉아 발바닥을 서로 붙이세요. 무릎을 바닥 쪽으로 내리세요.",
    "scapular_wall_slide": "벽에 등과 팔꿈치를 붙이세요. 팔을 천천히 올렸다 내리세요.",
    "band_pull_apart": "밴드를 어깨너비로 잡고 팔을 앞으로 펴세요. 가슴 앞에서 밴드를 벌리세요.",
}

STRETCH_ANIM = {
    "band_pull_apart": "bandPull", "scapular_wall_slide": "wallSlide", "thoracic_rotation": "openBook",
    "pushup_plus": "pushupPlus", "bodyweight_squat": "squat", "glute_bridge": "bridge", "walking_lunge": "lunge",
    "ankle_rocks": "ankleRock", "cross_body_shoulder": "crossBody", "overhead_triceps": "overheadTri",
    "upper_trap_stretch": "neckSide", "figure_four_glute": "figureFour", "butterfly_adductor": "butterfly",
}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("사용: python build.py <artifact.html>")
    (ROOT / "index.html").write_text(build(Path(sys.argv[1])), encoding="utf-8")
    print("index.html 생성")
