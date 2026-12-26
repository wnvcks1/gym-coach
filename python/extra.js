/* ---------- 2026-12-09 헬스장 메모 반영: 세트 칩·전체 진행·순서 보기·이어하기·알림·달력 ---------- */
/** 동적 스트레칭 1회 시간(초). 2초가 빠르다는 지적으로 30% 느리게 */
const STR_REP = 2.6;

/**
 * 유산소 한 줄 요약. 예: '6.0km/h · 경사 4% · 5분'
 * @param {object} st
 */
function cardioLine(st) {
  return (st.speed ? st.speed.toFixed(1) + 'km/h · 경사 ' + st.incline + '% · ' : '') + st.min + '분';
}

/**
 * 12/9 헬스장에서 정한 무게·메모를 한 번만 프로필에 넣음(이후 앱에서 바꾼 값은 유지).
 * @param {object} p Store.profile
 */
function notes1209(p) {
  const set = {
    chest_press_machine: { work: 0 },
    lat_pulldown: { work: 0 },
    shoulder_press_machine: { work: 0 },
    seated_cable_row: { work: 0 },
    cable_triceps_pushdown: { work: 0 },
    crunch_machine: { work: 0 },
  };
  Object.entries(set).forEach(([id, v]) => {
    p.machines[id] = Object.assign({}, (LIB.seed && LIB.seed[id]) || {}, p.machines[id] || {}, v);
  });
  p.n1209 = 1;
}

/** 지금까지 진행한 비율 0~100 (예상 시간 기준) */
function totalPct() {
  let all = 0, done = 0;
  S.steps.forEach((st, k) => {
    const s = stepSec(st); all += s;
    if (k < S.i) done += s;
    else if (k === S.i && S.mode !== 'intro') done += s * Math.min(1, (S.set - (S.mode === 'rest' ? 0 : 1)) / st.sets);
  });
  return all ? Math.round((done / all) * 100) : 0;
}

/**
 * 세트 버튼 줄. 끝낸 세트 ✓, 지금 세트 테두리, 누르면 그 세트로 바로 감.
 * @param {HTMLElement} box
 * @param {object} st
 */
function setChips(box, st) {
  box.textContent = '';
  box.classList.toggle('pair', !!(st && st.side));
  if (!st || st.kind === 'cardio' || st.sets < 2) return;
  for (let k = 1; k <= st.sets; k++) {
    const b = document.createElement('button');
    const done = S.mode !== 'intro' && (k < S.set || (k === S.set && S.mode === 'rest'));
    const now = S.mode === 'rest' ? k === S.set + 1 : k === S.set;
    b.className = done ? 'done' : now ? 'cur' : '';
    b.textContent = (done ? '✓ ' : now && S.mode !== 'intro' ? '▶ ' : '') + setLabel(st, k);
    if (now && S.mode === 'rest') { const n = document.createElement('small'); n.textContent = '다음'; b.appendChild(n); }  // 한 줄이면 칸 밖으로 나감
    b.setAttribute('aria-label', setLabel(st, k) + '로 이동');
    b.addEventListener('click', () => { Voice.unlock(); keepAwake(); S.pausedAt = 0; S.set = k; enterReady(); });
    box.appendChild(b);
  }
}

/* 위의 '7 / 18' 을 누르면 오늘 순서 전체: 끝낸 건 연한 회색, 남은 건 주황 */
$('stepPos').addEventListener('click', () => {
  if (!S.steps.length) return;
  const box = $('orderList'); box.textContent = '';
  S.steps.forEach((st, k) => {
    const d = document.createElement('div');
    d.className = 'ord' + (k < S.i ? ' done' : k === S.i ? ' cur' : '');
    const n = document.createElement('span'); n.className = 'num'; n.textContent = (k === S.i ? '▶ ' : '') + (k + 1);
    const t = document.createElement('span'); t.className = 'grow'; t.textContent = st.name;
    const s = document.createElement('span'); s.className = 'num';
    s.textContent = st.kind === 'lift' ? (workKg(st.id).kg ? workKg(st.id).kg + 'kg ' : '') + st.sets + '세트' : st.kind === 'cardio' ? st.min + '분' : '';
    d.append(n, t, s); box.appendChild(d);
  });
  $('orderTitle').textContent = '오늘 순서 · 예상 ' + Math.round(S.steps.reduce((a, x) => a + stepSec(x), 0) / 60) + '분';
  $('orderSheet').hidden = false;
  box.querySelectorAll('.grow').forEach((x) => fitLine(x, 11));
  box.querySelector('.cur')?.scrollIntoView({ block: 'center' });
});
$('orderSheet').addEventListener('click', (e) => { if (e.target.id === 'orderSheet' || e.target.id === 'orderClose') $('orderSheet').hidden = true; });

/* 다른 앱에 갔다 와도 이어서: 상태를 폰에 저장하고, 앱이 새로 열리면 복원. 알림 줄에 지금 단계 표시 */
const Bg = {
  key: '',
  save() {
    try {
      const keep = ['day', 'steps', 'i', 'set', 'mode', 't0', 'dur', 'pausedAt', 'lastTick', 'startedAt', 'results', 'repDone'];
      const o = { ts: Date.now(), active: S.active }; keep.forEach((k) => { o[k] = S[k]; });
      localStorage.setItem('gym.session', JSON.stringify(o));
    } catch (_) {}
  },
  /** 3시간 안에 하던 운동이 있으면 그 자리로 돌아감 */
  restore() {
    let o = null;
    try { o = JSON.parse(localStorage.getItem('gym.session') || 'null'); } catch (_) {}
    if (!o || !o.active || o.mode === 'done' || Date.now() - o.ts > 3 * 3600e3 || !o.steps || !o.steps.length) return;
    Object.assign(S, o); delete S.ts; S.active = true;
    show('session'); render();
    clearInterval(S.timer); S.timer = setInterval(tick, 100);
    document.addEventListener('pointerdown', () => { Voice.unlock(); keepAwake(); }, { once: true });
  },
  /** 알림 권한은 시작 버튼을 누를 때 한 번 물음 */
  ask() { try { if (window.Notification && Notification.permission === 'default') Notification.requestPermission().catch(() => {}); } catch (_) {} },
  note() {
    const st = cur();
    if (!st || !window.Notification || Notification.permission !== 'granted' || !navigator.serviceWorker) return;
    const k = S.i + '/' + S.set + '/' + S.mode + '/' + !!S.pausedAt;
    if (k === this.key) return;
    this.key = k;
    const end = new Date(S.t0 + S.dur);
    const what = S.mode === 'rest' ? '휴식 중 · ' + String(end.getHours()).padStart(2, '0') + ':' + String(end.getMinutes()).padStart(2, '0') + ':' + String(end.getSeconds()).padStart(2, '0') + '에 다음 ' + setLabel(st, S.set + 1)
      : S.mode === 'intro' ? '다음 기계 준비' : S.mode === 'feel' ? '느낌 고르기' : setLabel(st, S.set) + (st.kind === 'cardio' ? ' · ' + cardioLine(st) : '');
    navigator.serviceWorker.ready.then((r) => r.showNotification((S.pausedAt ? '⏸ ' : '▶ ') + st.name + ' (' + (S.i + 1) + '/' + S.steps.length + ')', {
      tag: 'gym-run', body: what + ' · 전체 ' + totalPct() + '%', silent: true, renotify: false, icon: 'icons/icon-192.png', badge: 'icons/icon-192.png',
    })).catch(() => {});
  },
  clear() {
    this.key = '';
    try { localStorage.removeItem('gym.session'); } catch (_) {}
    try { navigator.serviceWorker?.ready.then((r) => r.getNotifications({ tag: 'gym-run' })).then((ns) => (ns || []).forEach((n) => n.close())).catch(() => {}); } catch (_) {}
  },
};
const _render = render;
// eslint-disable-next-line no-func-assign
render = function (entry) {
  _render(entry);
  if (!S.active || S.mode === 'done') { Bg.clear(); return; }
  Bg.save(); Bg.note();
};
document.addEventListener('visibilitychange', () => { if (S.active) { Bg.save(); if (document.visibilityState === 'visible') tick(); } });

/* ---------- 기록 = 달력: 운동한 날에 '상체A 21분' ---------- */
let calYM = null;
$('openHistory').addEventListener('click', () => { const d = new Date(); calYM = [d.getFullYear(), d.getMonth()]; show('calendar'); renderCal(); });
$('calPrev').addEventListener('click', () => { calYM = calYM[1] ? [calYM[0], calYM[1] - 1] : [calYM[0] - 1, 11]; renderCal(); });
$('calNext').addEventListener('click', () => { calYM = calYM[1] < 11 ? [calYM[0], calYM[1] + 1] : [calYM[0] + 1, 0]; renderCal(); });

async function renderCal() {
  const [y, m] = calYM, logs = await Store.listLogs(), by = {};
  logs.forEach((l) => { const k = ymd(new Date(l.ts)); (by[k] = by[k] || []).push(l); });
  $('calTitle').textContent = y + '년 ' + (m + 1) + '월';
  const g = $('calGrid'); g.textContent = '';
  '일월화수목금토'.split('').forEach((w) => { const h = document.createElement('span'); h.className = 'h'; h.textContent = w; g.appendChild(h); });
  const first = new Date(y, m, 1), days = new Date(y, m + 1, 0).getDate(), today = ymd(new Date());
  for (let k = 0; k < first.getDay(); k++) g.appendChild(document.createElement('span'));
  let cnt = 0, secs = 0;
  for (let d = 1; d <= days; d++) {
    const key = ymd(new Date(y, m, d)), c = document.createElement('span'), ls = by[key] || [];
    c.textContent = d;
    if (ls.length) {
      const s = ls.reduce((a, l) => a + (l.secs || 0), 0);
      cnt++; secs += s; c.className = 'on';
      ls.forEach((l) => { const sm = document.createElement('small'); sm.textContent = dayLabel(l.day); c.appendChild(sm); });
      const sm = document.createElement('small'); sm.textContent = Math.round(s / 60) + '분'; c.appendChild(sm);
    }
    if (key === today) c.classList.add('today');
    g.appendChild(c);
  }
  $('calSum').textContent = cnt ? '이번 달 ' + cnt + '번 · 총 ' + Math.round(secs / 60) + '분' : '이번 달 기록 없음';
}

/* ---------- 2026-12-11 메모 반영: 한 줄 맞춤·카운트 소리·완료 화면 근육 그림 ---------- */
/**
 * 글자를 줄여서라도 한 줄에 다 들어가게 함.
 * @param {HTMLElement} el
 * @param {number} [min] 최소 글자 크기(px)
 */
function fitLine(el, min = 12) {
  if (!el || !el.offsetParent) return;
  el.style.fontSize = ''; el.style.whiteSpace = 'nowrap';
  let s = parseFloat(getComputedStyle(el).fontSize);
  while (el.scrollWidth > el.clientWidth + 1 && s > min) { s -= 1; el.style.fontSize = s + 'px'; }
}
const _render2 = render;
// eslint-disable-next-line no-func-assign
render = function (entry) {
  _render2(entry);
  ['introName', 'stageTop', 'stageName', 'feelTitle', 'doneSum'].forEach((k) => fitLine($(k)));
};

/**
 * 카운트 '삼·이·일·시작': 첫 터치 때 미리 받아 둔 소리를 바로 재생(늦게 열린 '이'가 '일'에 잘리던 것).
 * 다른 말과 똑같이 <audio> 로 틀어야 같은 목소리로 들림 — 버퍼 재생은 속도를 올리면 음높이까지 바뀌었음.
 */
const Cd = {
  el: {}, loading: false,
  load() {
    if (this.loading) return;
    this.loading = true;
    fetch('voice/map.json').then((r) => r.json()).then((m) => ['삼', '이', '일', '시작'].forEach((w) => {
      if (!m[w]) return;
      const a = new Audio('voice/' + m[w]); a.preload = 'auto'; a.load(); this.el[w] = a;
    })).catch(() => { this.loading = false; });
  },
  /** @param {string} w */
  say(w) {
    const a = this.el[w];
    if (!a) { Voice.say(w, { flush: true }); return; }
    Voice.stop();
    Object.values(this.el).forEach((x) => { if (x !== a) x.pause(); });
    a.playbackRate = Store.profile.rate || 1; a.currentTime = 0;
    a.play().catch(() => Voice.say(w, { flush: true }));
  },
};
document.addEventListener('pointerdown', () => Cd.load(), { capture: true });

/* 오늘 한 운동 → 근육 부위. 주동근은 진하게, 보조근·스트레칭은 연하게 */
const MUS = [[/가자미|비복|종아리|후경골/, 'calves'], [/광배|대원근/, 'lats'], [/내전|박근|치골/, 'adductor'], [/능형|중부 승모|중·하부 승모/, 'upperback'],
  [/둔근|대퇴근막장근/, 'glutes'], [/대퇴사두/, 'quads'], [/삼두|딥스/, 'triceps'], [/대흉근/, 'chest'], [/복사근/, 'oblique'], [/복직근|복횡근/, 'abs'],
  [/이두|상완근/, 'biceps'], [/상완요골|전완/, 'forearm'], [/장요근/, 'hipflexor'], [/삼각근|어깨|회전근개/, 'shoulder'], [/승모근 상부/, 'traps'],
  [/척추기립/, 'lowerback'], [/햄스트링/, 'hams']];
const STRETCH_MUS = {
  arm_circles: ['shoulder'], band_pull_apart: ['upperback', 'shoulder'], scapular_wall_slide: ['upperback', 'shoulder'], thoracic_rotation: ['chest', 'oblique'],
  pushup_plus: ['chest'], leg_swing_front: ['hams', 'hipflexor'], leg_swing_side: ['adductor', 'glutes'], bodyweight_squat: ['quads', 'glutes'], glute_bridge: ['glutes'],
  walking_lunge: ['quads', 'glutes'], ankle_rocks: ['calves'], doorway_chest_stretch: ['chest', 'shoulder'], cross_body_shoulder: ['shoulder'], lat_stretch: ['lats'],
  overhead_triceps: ['triceps'], upper_trap_stretch: ['traps'], standing_quad: ['quads'], seated_hamstring: ['hams'], figure_four_glute: ['glutes'],
  kneeling_hip_flexor: ['hipflexor'], wall_calf: ['calves'], butterfly_adductor: ['adductor'],
};
/**
 * 운동 id 목록 → {부위: 진하기 0~1}
 * @param {string[]} ids
 */
function bodyGroups(ids) {
  const g = {}, put = (k, v) => { g[k] = Math.max(g[k] || 0, v); };
  ids.forEach((id) => {
    const d = LIB.exercises[id];
    if (d) {
      (d.primary || []).forEach((m) => MUS.forEach(([r, k]) => { if (r.test(m)) put(k, 1); }));
      (d.secondary || []).forEach((m) => MUS.forEach(([r, k]) => { if (r.test(m)) put(k, 0.45); }));
    } else (STRETCH_MUS[id] || []).forEach((k) => put(k, 0.45));
  });
  return g;
}
/**
 * 앞·뒤 전신 그림 위에 오늘 자극된 근육을 빨갛게 겹침.
 * @param {HTMLElement} box
 * @param {string[]} ids
 */
function renderBody(box, ids) {
  box.textContent = '';
  const base = document.createElement('img'); base.src = 'img/body/base.webp'; base.alt = '오늘 자극된 근육'; box.appendChild(base);
  Object.entries(bodyGroups(ids)).forEach(([k, v]) => {
    const i = document.createElement('img'); i.src = 'img/body/' + k + '.webp'; i.alt = ''; i.style.opacity = v; box.appendChild(i);
  });
}

/* ---------- 2026-12-11 저녁 메모: 레그 익스텐션 15kg·빠르게, 없는 기계 빼기, 상체 기록 날짜, 새 버전 자동 반영 ---------- */
/**
 * 12/11 헬스장에서 정한 무게를 한 번만 프로필에 넣음.
 * @param {object} p Store.profile
 */
function notes1211(p) {
  p.machines.leg_extension = Object.assign({}, p.machines.leg_extension || {}, { work: 0 });
  p.n1211 = 1;
}
// 레그 익스텐션만 반복 30% 빠르게(1회 시간 × 0.7)
LIB.exercises.leg_extension.tempo = LIB.exercises.leg_extension.tempo.map((x) => Math.round(x * 70) / 100);
// 이 헬스장에 없는 기계는 루틴에서 뺌
const NO_MACHINE = ['leg_curl'];
Object.values(LIB.days).forEach((d) => { d.main = d.main.filter((x) => !NO_MACHINE.includes(x.id)); });
// 기록 날짜 한 번 보정
try {
  if (!localStorage.getItem('gym.fix1211')) {
    const arr = JSON.parse(localStorage.getItem('gym.logs') || '[]');
    arr.forEach((l) => { if (l.day === 'upperA' && ymd(new Date(l.ts)) === '2026-12-11') l.ts -= 2 * 864e5; });
    localStorage.setItem('gym.logs', JSON.stringify(arr));
    localStorage.setItem('gym.fix1211', '1');
  }
} catch (_) {}
// 새 버전이 깔리면 운동 중이 아닐 때 바로 새로 고침(옛 화면이 하루 종일 남던 것). 앱을 다시 볼 때마다 새 버전 확인
if (navigator.serviceWorker) {
  let had = !!navigator.serviceWorker.controller;
  navigator.serviceWorker.addEventListener('controllerchange', () => { if (had && !S.active) location.reload(); had = true; });
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') navigator.serviceWorker.getRegistration().then((r) => r && r.update()).catch(() => {});
  });
}

/* ---------- 2026-12-12: 완료 화면 몸 그림은 오늘 근력 운동 부위만(스트레칭·유산소 제외) ---------- */
/**
 * 완료 화면에 칠할 근력 운동 id. 끝낸 것 + 중간에 건너뛰며 지나간 것. 하나도 없으면(바로 종료) 오늘 계획의 근력 운동.
 * @param {object} e 세션 요약
 * @returns {string[]}
 */
function todayLifts(e) {
  const lift = (x) => x && x.kind === 'lift';
  let ids = (e.items || []).filter(lift).map((x) => x.id);
  S.steps.slice(0, S.i + 1).filter(lift).forEach((x) => ids.push(x.id));
  if (!ids.length) ids = S.steps.filter(lift).map((x) => x.id);
  return [...new Set(ids)];
}

/* ---------- 2026-12-16 헬스장 메모: 무게 4종, 안내 화면 kg 칸 ---------- */
/**
 * 12/16 헬스장에서 정한 무게·메모를 한 번만 프로필에 넣음.
 * @param {object} p Store.profile
 */
function notes1216p(p) {
  const set = {
    assisted_pullup_dip_machine: { work: 0 },
    pec_deck_fly: { work: 0 },
    cable_face_pull: { work: 0 },
    cable_woodchop: { work: 0 },
    dumbbell_lateral_raise: { work: 0 },  // 레터럴 레이즈 머신이 없어 덤벨로
  };
  Object.entries(set).forEach(([id, v]) => {
    p.machines[id] = Object.assign({}, (LIB.seed && LIB.seed[id]) || {}, p.machines[id] || {}, v);
  });
  p.n1216 = 1;
}

/**
 * 안내 화면 횟수도 무게처럼 바로 고치는 칸으로 바꿈. 고친 값은 그 운동에 저장돼 다음 운동 때도 그대로 나옴(buildPlan 이 읽음).
 * @param {object} st 지금 단계
 */
function repEdit(st) {
  const b = $('fReps');
  let inp = $('repIn');
  if (!inp) {
    inp = document.createElement('input');
    inp.id = 'repIn'; inp.type = 'number'; inp.inputMode = 'numeric'; inp.step = '1'; inp.min = '1';
    inp.setAttribute('aria-label', '한 세트 횟수');
    inp.addEventListener('change', () => {
      const id = inp.dataset.id, v = Number(inp.value);
      if (!Number.isInteger(v) || v < 1 || v > 50) { toast('1~50 사이 숫자로 넣어 주세요'); inp.value = cur().reps; return; }
      Store.profile.machines[id] = Object.assign({}, machineOf(id), { reps: v });
      S.steps.forEach((x) => { if (x.kind === 'lift' && x.id === id) x.reps = v; });
      Store.save(); render(); toast(exDef(id).name + ' ' + v + '회 저장됨');
    });
    b.after(inp);
  }
  const on = st.kind === 'lift' && !st.hold;
  inp.hidden = !on; b.hidden = on;
  if (on) { inp.dataset.id = st.id; inp.value = st.reps; }
}

/**
 * 안내 화면 kg 숫자를 바로 고칠 수 있는 칸으로 바꿈. 바꾸면 그 머신 작업 무게로 저장.
 * @param {object} st 지금 단계
 * @param {{kg: number|null, body?: boolean}} w workKg 결과
 */
function kgEdit(st, w) {
  const b = $('fKg');
  let inp = $('kgIn');
  if (!inp) {
    inp = document.createElement('input');
    inp.id = 'kgIn'; inp.type = 'number'; inp.inputMode = 'decimal'; inp.step = '0.5'; inp.min = '0';
    inp.setAttribute('aria-label', '작업 무게 kg');
    inp.addEventListener('change', () => {
      const id = inp.dataset.id, v = parseFloat(inp.value);
      if (!(v >= 0 && v < 500)) { toast('0~500 사이 숫자로 넣어 주세요'); return; }
      const m = Object.assign({}, machineOf(id));
      if (v > 0) m.work = v; else delete m.work;
      Store.profile.machines[id] = m;
      Store.save(); toast(exDef(id).name + ' ' + v + 'kg 저장됨');
    });
    b.after(inp);
  }
  const on = st.kind === 'lift' && !w.body;
  inp.hidden = !on; b.hidden = on;
  if (on) { inp.dataset.id = st.id; inp.value = w.kg ?? ''; inp.placeholder = '0'; }
}
