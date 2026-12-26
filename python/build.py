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
    # 종료 버튼: 기록 저장 후 완료 화면(총 운동 시간)을 보여줌 — 12/9 '몇 분 했는지 안 보임' 지적으로 바로 처음 화면 가던 것 되돌림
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
     ".photo img{width:100%;height:100%;object-fit:cover}\n.ek{position:relative;background:#fff}\n.ek img{position:absolute;inset:0;object-fit:contain}\n.ek .ek2{opacity:0}\n.ek .ek2.loop{transition:none;animation:ek 3.6s ease-in-out infinite}\n@keyframes ek{0%,22%{opacity:0}42%,64%{opacity:1}86%,100%{opacity:0}}"),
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


CSS_ADD = """.setchips{display:flex;gap:8px;justify-content:center;flex-wrap:wrap}
.setchips button{min-width:76px;min-height:46px;padding:0 12px;border-radius:12px;border:2px solid var(--line);background:var(--panel);color:var(--mute);font-weight:700;font-size:16px}
.setchips button.done{background:color-mix(in srgb,var(--work) 22%,var(--panel));color:var(--fg);border-color:transparent}
.setchips button.cur{border-color:var(--work);color:var(--work);background:var(--panel2)}
.tot{width:min(80vw,360px);height:10px;border-radius:5px;background:var(--panel2);overflow:hidden;flex:none}
.tot>i{display:block;height:100%;background:var(--ok);width:0;transition:width .3s}
#stageName{font-size:15px;color:var(--fg);letter-spacing:0}
#doneSum{font-size:24px}
.sheet{position:fixed;inset:0;background:rgba(0,0,0,.65);z-index:30;display:flex;align-items:flex-end}
.sheet>.card{width:100%;max-height:85vh;overflow-y:auto;border-radius:18px 18px 0 0}
.ord{display:flex;gap:10px;padding:9px 8px;font-size:17px;color:#ff6a13;font-weight:700;border-radius:10px}
.ord.done{color:#59636d;font-weight:400;text-decoration:line-through}
.ord.cur{background:var(--panel2);color:var(--work)}
.cal{display:grid;grid-template-columns:repeat(7,1fr);gap:4px;text-align:center}
.cal span{padding:6px 0;border-radius:10px;font-size:16px;min-height:50px}
.cal .h{color:var(--mute);font-size:12px;min-height:0;padding:0}
.cal .on{background:var(--work);color:var(--work-ink);font-weight:700}
.cal .today{outline:2px solid var(--rest)}
.cal small{display:block;font-size:11px;line-height:1.2;white-space:nowrap}
body{word-break:keep-all}
.ctrl .btn{white-space:nowrap;padding:0 4px;font-size:clamp(13px,4.2vw,17px)}
.ctrl .btn.big{font-size:clamp(20px,7vw,26px)}
.setchips{flex-wrap:nowrap}
.setchips button{flex:1 1 0;min-width:0;padding:0 6px;font-size:15px;white-space:nowrap}
.setchips button small{display:block;font-size:13px;line-height:1.1}
.setchips.pair{display:grid;grid-template-columns:1fr 1fr}
#kgIn,#repIn{width:100%;max-width:4.2em;font:inherit;font-weight:800;font-size:28px;line-height:1.1;text-align:center;color:inherit;background:transparent;border:0;border-bottom:2px dashed #3cc;border-radius:0;padding:0;margin:0 auto;display:block}
#kgIn[hidden],#repIn[hidden]{display:none}
.bodymap{position:relative;width:min(88vw,440px);aspect-ratio:@@BODY_AR@@;background:#fff;border-radius:16px;overflow:hidden;flex:none}
.bodymap img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain}
"""

HTML_ADD = """<section class="screen scroll" id="calendar" hidden>
    <div class="row"><h2 class="grow">기록</h2><button class="btn small ghost" data-back>닫기</button></div>
    <div class="row"><button class="btn small ghost" id="calPrev" aria-label="이전 달">◀</button><h3 class="grow" id="calTitle" style="text-align:center"></h3><button class="btn small ghost" id="calNext" aria-label="다음 달">▶</button></div>
    <div class="cal" id="calGrid"></div>
    <p class="mute" id="calSum"></p>
  </section>
</div>
<div class="sheet" id="orderSheet" hidden><div class="card"><div class="row"><h3 class="grow" id="orderTitle">오늘 순서</h3><button class="btn small ghost" id="orderClose">닫기</button></div><div id="orderList"></div></div></div>
<div class="toast" id="toast" hidden></div>"""

# 12/9 헬스장 메모 반영 (python/extra.js 와 짝)
PATCHES2 = [
    ("@media (prefers-reduced-motion:reduce)", CSS_ADD + "@media (prefers-reduced-motion:reduce)"),
    ("</div>\n<div class=\"toast\" id=\"toast\" hidden></div>", HTML_ADD),
    ('<span class="mute num grow" id="stepPos" style="font-size:18px">1 / 12</span>',
     '<button class="mute num grow" id="stepPos" style="font-size:18px;text-align:left;min-height:44px;text-decoration:underline dotted" aria-label="오늘 순서 보기">1 / 12</button>'),
    ('<b id="fSets">3</b><span>세트</span>', '<b id="fSets">3</b><span id="fSetsL">세트</span>'),
    ('<div class="fact"><b id="fTime">', '<div class="fact" id="fTimeBox"><b id="fTime">'),
    ('<p class="mute" id="kgNote" style="font-size:14px"></p>', '<p class="mute" id="kgNote" style="font-size:14px"></p>\n      <div class="setchips" id="introSets"></div>'),
    ('<svg class="anim" id="stageAnim"', '<p class="label" id="stageName"></p><div class="tot"><i id="totFill"></i></div>\n      <svg class="anim" id="stageAnim"'),
    ('<div class="dots" id="setDots"></div>', '<div class="setchips" id="setDots"></div>'),
    ("['home', 'session', 'machines', 'editor', 'history']", "['home', 'session', 'machines', 'editor', 'history', 'calendar']"),
    # 동적 스트레칭 박자 2초 → STR_REP(2.6초)
    ("const one = st.mode === 'hold' ? st.n : st.n * 2;", "const one = st.mode === 'hold' ? st.n : st.n * STR_REP;"),
    ("else if (st.kind === 'stretch') S.dur = (st.mode === 'hold' ? st.n : st.n * 2) * 1000;", "else if (st.kind === 'stretch') S.dur = (st.mode === 'hold' ? st.n : st.n * STR_REP) * 1000;"),
    ("const rs = st.kind === 'lift' ? repSec(exDef(st.id)) * 1000 : 2000;", "const rs = st.kind === 'lift' ? repSec(exDef(st.id)) * 1000 : STR_REP * 1000;"),
    ("      } else ekPose(frac < 0.5 ? frac * 2 : 2 - frac * 2);", "      } else ekPose(CYC.has(st.id) ? frac : frac < 0.5 ? frac * 2 : 2 - frac * 2);"),
    # 유산소: 속도·경사·분을 칸에 그대로, '분 소요' 칸은 숨김
    ("steps.push({ kind: 'cardio', id: c.id, phase, name: d.name, min: c.min, note: c.note, sets: 1 });",
     "steps.push({ kind: 'cardio', id: c.id, phase, name: d.name, min: c.min, note: c.note, sets: 1, speed: c.speed, incline: c.incline });"),
    ("speech = st.name + ' ' + st.min + '분. ' + (st.note || '')",
     "speech = st.name + (st.speed ? ', 속도 ' + st.speed + ', 경사 ' + st.incline + '퍼센트로 ' : ' ') + st.min + '분. ' + (st.note || '')"),
    ("""      $('fKg').textContent = st.min; $('fKgL').textContent = '분';
      $('fReps').textContent = '-'; $('fRepsL').textContent = '회'; $('fSets').textContent = '1';""",
     """      const c = st.speed ? [[st.speed.toFixed(1), 'km/h 속도'], [st.incline + '%', '경사'], [st.min, '분']] : [[st.min, '분'], ['-', ''], ['-', '']];
      $('fKg').textContent = c[0][0]; $('fKgL').textContent = c[0][1];
      $('fReps').textContent = c[1][0]; $('fRepsL').textContent = c[1][1];
      $('fSets').textContent = c[2][0]; $('fSetsL').textContent = c[2][1];"""),
    ("    if (st.kind === 'lift') {\n      const w = workKg(st.id);\n      $('fKg')",
     "    $('fSetsL').textContent = '세트';\n    if (st.kind === 'lift') {\n      const w = workKg(st.id);\n      $('fKg')"),
    ("    $('fTime').textContent = Math.max(1, Math.round(stepSec(st) / 60));",
     "    $('fTime').textContent = Math.max(1, Math.round(stepSec(st) / 60));\n    $('fTimeBox').hidden = st.kind === 'cardio';\n    $('fTimeBox').parentElement.style.gridTemplateColumns = st.kind === 'cardio' ? 'repeat(3,minmax(0,1fr))' : '';"),
    ("$('kgNote').textContent = w.how +", "$('kgNote').textContent = (machineOf(st.id).memo ? machineOf(st.id).memo + ' · ' : '') + w.how +"),
    ("st.kind === 'cardio' ? (st.note || '') : (st.mode === 'hold'", "st.kind === 'cardio' ? cardioLine(st) : (st.mode === 'hold'"),
    ("else if (st.kind === 'cardio') s.textContent = st.min + '분 · ' + (st.note || '');", "else if (st.kind === 'cardio') s.textContent = cardioLine(st) + ' · ' + (st.note || '');"),
    # 세트 칩 + 전체 진행
    ("""  const dots = $('setDots'); dots.textContent = '';
  for (let k = 1; k <= st.sets; k++) {
    const i = document.createElement('i');
    i.className = k < S.set || (k === S.set && S.mode === 'rest') ? 'on' : k === S.set ? 'cur' : '';
    dots.appendChild(i);
  }""", """  setChips($('setDots'), st);
  const pct = totalPct();
  $('stageName').textContent = st.name + ' · 전체 ' + pct + '%';
  $('totFill').style.width = pct + '%';"""),
    ("    main.textContent = '시작'; main.className = 'btn big go';\n    prev.textContent = '이전'; skip.textContent = '다음';",
     "    setChips($('introSets'), st);\n    main.textContent = '시작'; main.className = 'btn big go';\n    prev.textContent = '이전'; skip.textContent = '다음';"),
    # 이전·다음: 세트 안에서만 한 칸씩(처음 세트로 돌아가거나 다른 운동으로 넘어가지 않게)
    ("""  S.pausedAt = 0;
  if (S.mode === 'intro') { if (S.i > 0) S.i--; }
  enterIntro();""", """  S.pausedAt = 0;
  if (S.mode === 'intro') { if (S.i > 0) S.i--; enterIntro(); return; }
  if (S.set > 1) { S.set--; enterReady(); return; }
  enterIntro();"""),
    ("  if (S.mode === 'work' || S.mode === 'ready') { if (st.kind === 'lift') { finishStep(); return; } }",
     "  if (S.mode === 'ready' && S.set < st.sets) { S.set++; enterReady(); return; }\n  if (S.mode === 'work' || S.mode === 'ready') { if (st.kind === 'lift') { finishStep(); return; } }"),
    ("""  prev.textContent = S.mode === 'rest' ? '+30초' : '이전';
  skip.textContent = S.mode === 'rest' ? '휴식 끝' : '다음';""",
     """  prev.textContent = S.mode === 'rest' ? '+30초' : S.set > 1 ? '이전 세트' : '처음 안내';
  skip.textContent = S.mode === 'rest' ? '휴식 끝' : S.set < st.sets ? (S.mode === 'work' ? '세트 끝' : '다음 세트') : '운동 끝';"""),
    ("$('doneSum').textContent = dayLabel(S.day) + ' · ' + Math.round((e.secs || 0) / 60) + '분 · 다음은 ' + dayLabel(curDayKey());",
     "$('doneSum').textContent = '총 ' + Math.round((e.secs || 0) / 60) + '분 운동 · ' + dayLabel(S.day) + ' · 다음은 ' + dayLabel(curDayKey());"),
    # 12/9 무게·메모 한 번 반영 (db 경로 포함)
    ("if (!this.profile.r12) { this.profile.rate = 1.2; this.profile.r12 = 1; this.cacheLocal(); }",
     "if (!this.profile.r12) { this.profile.rate = 1.2; this.profile.r12 = 1; this.cacheLocal(); }\n    if (!this.profile.n1209) { notes1209(this.profile); this.cacheLocal(); }\n    if (!this.profile.n1211) { notes1211(this.profile); this.cacheLocal(); }\n    if (!this.profile.n1216) { notes1216p(this.profile); this.cacheLocal(); }"),
    ("      if (!this.profile.r12) { this.profile.rate = 1.2; this.profile.r12 = 1; }\n",
     "      if (!this.profile.r12) { this.profile.rate = 1.2; this.profile.r12 = 1; }\n      if (!this.profile.n1209) notes1209(this.profile);\n      if (!this.profile.n1211) notes1211(this.profile);\n      if (!this.profile.n1216) notes1216p(this.profile);\n"),
    ("  clearInterval(S.timer); S.timer = setInterval(tick, 100);\n}", "  clearInterval(S.timer); S.timer = setInterval(tick, 100);\n  Bg.ask();\n}"),
    ("/* ---------- 부팅 ---------- */", "@@EXTRA@@/* ---------- 부팅 ---------- */"),
    ("Store.init().then(() => { if (!S.active) renderHome(); });", "Bg.restore();\nStore.init().then(() => { if (!S.active) renderHome(); });"),
]


# 2026-12-11 메모 반영 (python/extra.js 뒷부분과 짝)
PATCHES3 = [
    # '전체 화면을 종료하려면…' 안내 창이 매번 떠서 전체 화면 요청을 끔
    ("function goFullscreen() { try { document.documentElement.requestFullscreen?.({ navigationUI: 'hide' }).catch(() => {}); } catch (_) {} }",
     "function goFullscreen() {}"),
    # 안내 화면 위 '본운동 · 다음 기계로 이동', '주동근 …' 문구 빼기
    ("    $('introKicker').textContent = st.phase + (st.kind === 'lift' ? ' · 다음 기계로 이동' : '');", "    $('introKicker').hidden = true;"),
    ("    $('introMuscle').textContent = d.primary ? '주동근 ' + d.primary.join(', ') + (d.secondary && d.secondary.length ? ' · 보조 ' + d.secondary.join(', ') : '') : (d.target || '');",
     "    $('introMuscle').hidden = true;"),
    # 회수는 '8-12' 대신 숫자 하나
    ("$('fReps').textContent = st.hold || (st.lo && st.lo !== st.reps ? st.lo + '-' + st.reps : st.reps);", "$('fReps').textContent = st.hold || st.reps;"),
    ("$('feelQ').textContent = '모든 세트에서 ' + st.reps + '회를 채웠나요? (하한 ' + (st.lo || 8) + '회)';", "$('feelQ').textContent = '모든 세트에서 ' + st.reps + '회를 채웠나요?';"),
    # '저장된 작업 무게' 문구 빼기
    ("$('kgNote').textContent = (machineOf(st.id).memo ? machineOf(st.id).memo + ' · ' : '') + w.how + (w.kg && st.warmupSet ? ' · 첫 기계는 이 무게 절반으로 10회 몸풀기 1세트 먼저' : '') + (st.side ? ' · 세트마다 왼쪽·오른쪽 번갈아' : '');",
     "$('kgNote').textContent = [machineOf(st.id).memo, w.how === '저장된 작업 무게' ? '' : w.how, w.kg && st.warmupSet ? '첫 기계는 이 무게 절반으로 10회 몸풀기 1세트 먼저' : '', st.side ? '세트마다 왼쪽·오른쪽 번갈아' : ''].filter(Boolean).join(' · ');"),
    # 완료 화면: 맨 위 큰 총 시간 + 오늘 자극된 근육 전신 그림, 종목 목록은 뺌
    ("""      <h1>오늘 운동 끝</h1>
      <p class="sub" id="doneSum"></p>
      <div class="list" id="doneList" style="width:100%;text-align:left"></div>""",
     """      <p class="label">오늘 운동 끝 · 총 운동 시간</p>
      <div class="num" id="doneMin" style="font-size:min(22vw,12vh);line-height:1;font-weight:800;color:var(--work)">0분</div>
      <div class="bodymap" id="doneBody"></div>
      <p class="sub" id="doneSum"></p>"""),
    ("""    $('doneSum').textContent = '총 ' + Math.round((e.secs || 0) / 60) + '분 운동 · ' + dayLabel(S.day) + ' · 다음은 ' + dayLabel(curDayKey());
    const box = $('doneList'); box.textContent = '';
    (e.items || []).filter((x) => x.kind === 'lift').forEach((x) => {
      const d = document.createElement('div'); d.className = 'item';
      const g = document.createElement('div'); g.className = 'grow';
      const t = document.createElement('div'); t.className = 't'; t.textContent = x.name;
      const s = document.createElement('div'); s.className = 's'; s.textContent = (x.kg ? x.kg + 'kg · ' : '') + x.reps + '회 × ' + x.sets + '세트' + (x.feel ? ' · ' + ({ easy: '쉬움', ok: '적당', hard: '힘듦' })[x.feel] : '');
      g.append(t, s); d.append(g); box.append(d);
    });
    main.textContent = '처음 화면'; main.className = 'btn big go';""",
     """    $('doneMin').textContent = Math.round((e.secs || 0) / 60) + '분';
    $('doneSum').textContent = dayLabel(S.day) + ' · 다음은 ' + dayLabel(curDayKey());
    renderBody($('doneBody'), todayLifts(e));
    main.textContent = '처음 화면'; main.className = 'btn big go'; main.style.gridColumn = '1 / -1';"""),
    ("  $('phaseChip').textContent = st.phase;\n", "  main.style.gridColumn = '';\n  $('phaseChip').textContent = st.phase;\n"),
    # 3·2·1 카운트: 미리 풀어 둔 소리로 바로 재생('이'가 늦게 불려 '일'에 잘리던 것)
    # 12/11 저녁 메모: 모르는 무게는 '?' 대신 0kg, '첫 주 측정' 안내 빼기
    ("$('fKg').textContent = w.body ? '-' : (w.kg ?? '?');", "$('fKg').textContent = w.body ? '-' : (w.kg ?? 0);"),
    ("  if (!m.max) return { kg: null, how: '첫 주 측정: 12회 하면 2~3개 남는 칸을 찾고 끝나면 적어 주세요' };", "  if (!m.max) return { kg: null, how: '' };"),
    ("  const missing = steps.filter((s) => s.kind === 'lift' && !workKg(s.id).kg && !workKg(s.id).body).length;\n  $('noteLine').textContent = missing ? '무게 미정 ' + missing + '개: 첫 주에 측정. 운동 끝나고 머신·무게에 최대 무게를 넣으면 다음부터 한 칸 아래에서 시작함.' : '';",
     "  $('noteLine').textContent = '';"),
    ("Voice.say(['', '일', '이', '삼'][left], { flush: true });", "Cd.say(['', '일', '이', '삼'][left]);"),
    # 12/16: 10회 이상 세트는 5개 남았을 때 알려 줌 (예: 15회 → '열, 이제 다섯 개 남았습니다')
    ("Voice.say(koCount(rep), { flush: true });",
     "Voice.say(koCount(rep) + (st.kind === 'lift' && st.reps >= 10 && st.reps - rep === 5 ? ', 이제 다섯 개 남았습니다' : ''), { flush: true });"),
    # 12/16: 안내 화면에서 머신마다 kg 바로 적기
    ("$('fKg').textContent = w.body ? '-' : (w.kg ?? 0); $('fKgL').textContent = w.body ? '맨몸' : 'kg';",
     "$('fKg').textContent = w.body ? '-' : (w.kg ?? 0); $('fKgL').textContent = w.body ? '맨몸' : 'kg'; kgEdit(st, w);"),
    # 12/26: 횟수도 안내 화면에서 바로 고치고, 마지막에 고친 값으로 다음 운동을 짬
    ("    $('fTimeBox').hidden = st.kind === 'cardio';", "    repEdit(st);\n    $('fTimeBox').hidden = st.kind === 'cardio';"),
    ("phase: '본운동', name: d.name, sets: m.sets, reps: m.reps,", "phase: '본운동', name: d.name, sets: m.sets, reps: machineOf(m.id).reps || m.reps,"),
    ("phase: '코어', name: d.name, sets: m.sets, reps: m.reps,", "phase: '코어', name: d.name, sets: m.sets, reps: machineOf(m.id).reps || m.reps,"),
    ("  Voice.say('시작', { flush: true });\n  render();", "  Cd.say('시작');\n  render();"),
    # 기록 = 달력(extra.js renderCal). 글 목록 화면 처리는 뺌
    ("$('openHistory').addEventListener('click', async () => {\n  show('history');\n  const logs = await Store.listLogs();\n  const prs = {};\n  logs.forEach((l) => (l.items || []).forEach((x) => {\n    if (x.kind !== 'lift' || !x.kg) return;\n    if (!prs[x.id] || x.kg > prs[x.id].kg) prs[x.id] = { name: x.name, kg: x.kg, ts: l.ts };\n  }));\n  const pl = $('prList'); pl.textContent = '';\n  const ph = document.createElement('p'); ph.className = 'label'; ph.textContent = '종목별 최고 작업 무게'; pl.appendChild(ph);\n  Object.values(prs).forEach((p) => {\n    const d = document.createElement('div'); d.className = 'item';\n    const t = document.createElement('div'); t.className = 't grow'; t.textContent = p.name;\n    const v = document.createElement('div'); v.className = 'num'; v.style.fontSize = '24px'; v.textContent = p.kg + 'kg';\n    d.append(t, v); pl.appendChild(d);\n  });\n  if (!Object.keys(prs).length) { const e = document.createElement('p'); e.className = 'mute'; e.textContent = '아직 기록이 없습니다. 첫 운동을 끝내면 여기에 쌓입니다.'; pl.appendChild(e); }\n  const ll = $('logList'); ll.textContent = '';\n  logs.forEach((l) => {\n    const c = document.createElement('div'); c.className = 'card';\n    const dt = new Date(l.ts);\n    const h = document.createElement('h3'); h.textContent = (dt.getMonth() + 1) + '/' + dt.getDate() + ' ' + dayLabel(l.day) + ' · ' + Math.round(l.secs / 60) + '분';\n    const ul = document.createElement('ul'); ul.className = 'cues';\n    fillList((l.items || []).filter((x) => x.kind === 'lift').map((x) => x.name + ' ' + (x.kg ? x.kg + 'kg ' : '') + x.reps + '×' + x.sets + (x.feel ? ' (' + ({ easy: '쉬움', ok: '적당', hard: '힘듦' })[x.feel] + ')' : '')), ul);\n    c.append(h, ul); ll.appendChild(c);\n  });\n});\n", ""),
]


def build(src: Path) -> str:
    """원본 HTML 에 패치를 적용함.

    Args:
        src: claude.ai Artifact 에서 받은 HTML 경로

    Returns:
        패치된 HTML
    """
    html = src.read_text(encoding="utf-8")
    for old, new in PATCHES + PATCHES2 + PATCHES3:
        if html.count(old) != 1:
            raise SystemExit(f"패치 위치를 정확히 1곳에서 못 찾음: {old[:60]!r}")
        html = html.replace(old, new)
    html = html.replace("@@EXTRA@@", (Path(__file__).parent / "extra.js").read_text(encoding="utf-8") + "\n")
    base = ROOT / "img" / "body" / "base.webp"  # 완료 화면 전신 그림(make_body.py)
    if base.exists():
        from PIL import Image
        w, h = Image.open(base).size
        html = html.replace("@@BODY_AR@@", f"{w}/{h}")
    else:
        html = html.replace("@@BODY_AR@@", "16/9")
    return apply_photos(apply_breathing(html))


ANIM_JS = """/**
 * 동작 그림 n장(시작·중간·끝)을 겹쳐 넣음. loop 면 계속 오가고(ANIM_LOOP), 아니면 ekPose 가 박자에 맞춤.
 * @param {HTMLElement} box
 * @param {string} id
 * @param {boolean} loop
 */
function fillAnim(box, id, loop) {
  if (box.dataset.id === id && !!box.dataset.loop === !!loop && box.querySelector('.ek2')) return;  // 같은 그림이면 다시 안 깔아 처음부터 안 돌아감
  box.dataset.t0 = Date.now();
  box.textContent = ''; box.classList.add('ek'); box.dataset.id = id;
  if (loop) box.dataset.loop = '1'; else delete box.dataset.loop;
  for (let n = 1; n <= (ANIM_N[id] || 2); n++) {
    const i = document.createElement('img');
    i.alt = n === 1 ? '동작 그림' : ''; i.src = 'img/anim/' + id + '-' + n + '.webp';
    if (n > 1) i.className = 'ek2';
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
 * 그림 자세. 0=시작, 1=끝(사이 값은 중간 그림을 거쳐 감). 원 동작(CYC)은 1 에서 다시 시작 자세로 이어짐.
 * 한 번에 그림 한 장만 보임: 두 장을 반투명으로 겹치면 팔다리가 여러 개로 보이는 잔상이 생김 (Chan 2026-12-16)
 * @param {number} f
 * @param {HTMLElement} [box]
 */
function ekPose(f, box) {
  box = box || document.getElementById('stageEk');
  const top = box ? [...box.querySelectorAll('.ek2')] : [];
  if (!top.length) return;
  const n = top.length + 1, cyc = CYC.has(box.dataset.id);
  f = Math.max(0, Math.min(1, f));
  const i = cyc ? Math.floor((f % 1) * n) % n : Math.round(f * (n - 1));
  top.forEach((im, k) => { im.style.opacity = k + 1 === i ? '1' : '0'; });
}
const CYC = new Set(['arm_circles', 'treadmill', 'elliptical', 'stair_climber', 'stationary_bike']);
// 한 사이클 시간: 걷기 두 걸음 1.6초, 일립티컬 한 바퀴 1.4초, 계단 두 칸 1.8초, 페달 한 바퀴 1초
const CYC_T = { treadmill: 1600, elliptical: 1400, stair_climber: 1800, stationary_bike: 1000 };
// 안내 화면 그림 반복: 시작에서 잠깐 멈춤 → 끝까지 → 멈춤 → 되돌아옴 (원 동작은 한 방향으로 계속)
setInterval(() => {
  document.querySelectorAll('.ek[data-loop]').forEach((b) => {
    if (!b.offsetParent) return;
    const n = b.querySelectorAll('img').length, cyc = CYC.has(b.dataset.id);
    const T = cyc ? CYC_T[b.dataset.id] || 4000 : 5400, t = ((Date.now() - (+b.dataset.t0 || 0)) % T) / T;
    const e = (x) => x * x * (3 - 2 * x);
    ekPose(cyc ? t : t < 0.12 ? 0 : t < 0.47 ? e((t - 0.12) / 0.35) : t < 0.6 ? 1 : t < 0.95 ? 1 - e((t - 0.6) / 0.35) : 0, b);
  });
}, 50);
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
    anim_n = {i: sum(1 for f in (root / "img" / "anim").glob(i + "-*.webp") if f.stem[len(i) + 1:].isdigit()) for i in anim}  # stabilize.py 중간 장 포함(10장 넘음)
    anim_ai = sorted({f.name.rsplit("-", 1)[0] for d in ("gemini_anim", "gemini_anim3") for f in (root / "result" / d).glob("*.png")})  # 출처 표기 없음
    reps = [
        ("function machineOf(id) { return Store.profile.machines[id] || (LIB.seed && LIB.seed[id]) || {}; }",
         "const IMG = " + json.dumps(img, ensure_ascii=False) + ";\n"
         "const ANIM = new Set(" + json.dumps(anim) + ");\n"
         "const ANIM_AI = new Set(" + json.dumps(anim_ai) + ");\n"
         "const ANIM_N = " + json.dumps(anim_n) + ";\n" + ANIM_JS +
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
    apply_notes(lib)
    html = html[: m.start(1)] + json.dumps(lib, ensure_ascii=False) + html[m.end(1):]
    # 스트레칭 빈칸 채우기: 막대 인형 동작 13개를 ANIMS 끝에 추가
    anchor = "};\nconst SEG = "
    if html.count(anchor) != 1:
        raise SystemExit("ANIMS 끝을 못 찾음")
    extra = (Path(__file__).parent / "anims.js").read_text(encoding="utf-8")
    return html.replace(anchor, extra + anchor)


def apply_notes(lib: dict) -> None:
    """2026-12-09 헬스장 메모 반영: 트레드밀 속도·경사 숫자로, 광배 스트레칭 방법 교체.

    Args:
        lib: LIB 딕셔너리(제자리 수정)
    """
    for day in lib["days"].values():
        for c, sp, inc, note in ((day["warmup"]["cardio"], 7.0, 4, "대화하면서 걸을 수 있는 강도"),
                                 (day["cardio"], 6.0, 10, "숨차지만 대화는 되는 강도")):
            if c["id"] == "treadmill":
                c.update(speed=sp, incline=inc, note=note)
    # '광부 스트레칭이 뭔지 모르겠다' → 흰색 트위스트 기구(또는 아무 손잡이) 잡고 엉덩이 뒤로 빼는 방법으로
    lib["stretches"]["lat_stretch"].update(
        name="광배 스트레칭(손잡이 잡고 엉덩이 뒤로)", side=False, n=30,
        cue="흰색 트위스트 기구 손잡이(없으면 아무 기둥·손잡이)를 가슴 높이에서 두 손으로 잡고 한 걸음 물러나세요. "
            "팔을 쭉 편 채 엉덩이를 뒤로 빼며 상체를 숙이고, 머리는 두 팔 사이로. 겨드랑이 아래 옆구리가 늘어나면 30초 버팁니다.")
    notes1216(lib)
    # 12/26 헬스장 메모: 체스트 프레스 12 → 15회
    lib["exercises"]["chest_press_machine"]["reps"] = 15
    for d in lib["days"].values():
        for m in d["main"]:
            if m["id"] == "chest_press_machine":
                m["reps"] = 15


def notes1216(lib: dict) -> None:
    """2026-12-16 헬스장 메모: 어시스트 풀업은 있음, 페이스풀 도르래 15칸, 우드찹 30% 느리게, 레터럴 레이즈 머신 없음 → 덤벨.

    Args:
        lib: LIB 딕셔너리(제자리 수정)
    """
    ex = lib["exercises"]
    ex["assisted_pullup_dip_machine"]["name"] = "어시스트 풀업"
    ex["cable_face_pull"]["cues"][0] = "도르래를 15칸(얼굴 높이)에, 로프 부착."
    ex["cable_woodchop"]["tempo"] = [round(x * 1.3, 2) for x in ex["cable_woodchop"]["tempo"]]
    ex["dumbbell_lateral_raise"] = {
        "name": "덤벨 레터럴 레이즈", "en": "Dumbbell Lateral Raise", "cat": "upper",
        "primary": ["측면 삼각근"], "secondary": ["승모근 상부", "전면 삼각근"], "load": "dumbbell",
        "breathing": "팔을 들 때 내쉬세요. 내릴 때 들이쉬세요.",
        "cues": ["양손에 덤벨을 들고 발은 골반 너비, 무릎은 살짝 굽힘.",
                 "팔꿈치를 살짝 굽힌 채 고정하고 옆으로 들어 올린다.",
                 "어깨 높이까지만. 새끼손가락이 엄지보다 살짝 높게.",
                 "내릴 땐 3초 동안 천천히, 허벅지 옆에 닿기 직전까지."],
        "mistakes": ["몸을 흔들어 반동으로 올림.", "승모근으로 으쓱하며 올림.", "너무 무거워 어깨 위까지 못 올리고 팔꿈치가 굽혀짐."],
        "mind": "손이 아니라 팔꿈치로 벽을 옆으로 민다는 느낌. 어깨 옆면에 집중.",
        "setup": 20, "rx": "3세트 x 12-15회, 휴식 60초. 첫날 4kg부터, 15회가 쉬우면 한 단계 올림.",
        "tempo": [1, 1, 3], "sets": 3, "reps": 15, "rest": 60, "pct": None,
        "cueUp": "팔 들 때 · 내쉬기", "cueDown": "팔 내릴 때 · 들이쉬기",
    }
    for d in lib["days"].values():
        for m in d["main"]:
            if m["id"] == "lateral_raise_machine":
                m["id"] = "dumbbell_lateral_raise"


# 바닥·벽 동작은 어디서 어떻게 하는지 먼저 말해 줌 (Chan: 기구가 안 보여 감이 안 옴)
STRETCH_CUE = {
    "glute_bridge": "매트에 등을 대고 누워 무릎을 세우세요. 엉덩이를 들어 1초 멈추세요.",
    "figure_four_glute": "매트에 누워 한쪽 발목을 반대 무릎 위에 올리세요. 아래 다리를 가슴 쪽으로 당기세요.",
    "thoracic_rotation": "매트에 옆으로 누워 무릎을 90도로 굽혀 붙이세요. 아래 팔은 바닥에 쭉 붙인 채, 위쪽 팔만 반대편 바닥까지 여세요. 시선은 손을 따라갑니다.",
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
