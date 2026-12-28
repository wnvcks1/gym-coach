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

/* ---------- 2026-12-11 저녁 메모: 레그 익스텐션 빠르게, 없는 기계 빼기, 새 버전 자동 반영 ---------- */
// 레그 익스텐션만 반복 30% 빠르게(1회 시간 × 0.7)
LIB.exercises.leg_extension.tempo = LIB.exercises.leg_extension.tempo.map((x) => Math.round(x * 70) / 100);
// 이 헬스장에 없는 기계는 루틴에서 뺌
const NO_MACHINE = ['leg_curl'];
Object.values(LIB.days).forEach((d) => { d.main = d.main.filter((x) => !NO_MACHINE.includes(x.id)); });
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

/* ---------- 2026-12-29: 기록 백업(내 서버)과 그림·음성 폰 저장 ---------- */
/**
 * localStorage 의 JSON 읽기. 없거나 깨졌으면 d.
 * @param {string} k
 * @param {*} d
 */
function lsGet(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch (_) { return d; } }
/** @param {ArrayBuffer|Uint8Array} buf */
async function sha256(buf) { return [...new Uint8Array(await crypto.subtle.digest('SHA-256', buf))].map((b) => b.toString(16).padStart(2, '0')).join(''); }

/**
 * 무게·메모·기록·내가 찍은 사진을 서버에 백업. 가입·로그인 없음: 이 폰만 아는 열쇠를 헤더로 보내고, 서버는 PC 가 승인한 열쇠만 받음.
 * 아래 주소와 키는 공개돼도 되는 값(승인된 열쇠가 없으면 아무것도 못 읽고 못 씀, python/backup.sql).
 */
const Backup = {
  url: 'https://ccxhqakbmfgnqmdacdps.supabase.co/rest/v1/rpc/', pub: 'sb_publishable_ZVXS8yXokuAL-x6UstHIFw_x1XC5oJn',
  timer: 0, poll: 0, busy: false,
  link() { return lsGet('gym.link', {}); },
  setLink(o) { localStorage.setItem('gym.link', JSON.stringify(o)); this.line(); },
  /**
   * @param {string} fn 서버 함수 이름
   * @param {object} [body]
   */
  async rpc(fn, body = {}) {
    const res = await fetch(this.url + fn, { method: 'POST', body: JSON.stringify(body),
      headers: { apikey: this.pub, 'Content-Type': 'application/json', 'x-gym-key': localStorage.getItem('gym.key') || '' } });
    if (!res.ok) throw Object.assign(new Error('서버 응답 ' + res.status), { status: res.status });
    return res.json();
  },
  /** 새로 깐 폰인지(적은 무게도 기록도 없음). 이때는 빈 값을 올리지 않고 백업부터 불러옴 */
  fresh() { return !lsGet('gym.logs', []).length && !Object.keys(Store.profile.machines).length; },
  items() {
    const out = lsGet('gym.logs', []).map((l) => ({ kind: 'log', id: String(l.id), data: l }));
    if (!this.fresh()) out.push({ kind: 'profile', id: 'me', data: Store.profile });
    Object.keys(localStorage).filter((k) => k.startsWith('gym.photo.')).forEach((k) => out.push({ kind: 'photo', id: k.slice(10), data: localStorage.getItem(k) }));
    return out;
  },
  soon() { clearTimeout(this.timer); this.timer = setTimeout(() => this.sync(), 1500); },
  /** 서버에 없는 것·바뀐 것만 올림. 실패하면 다음에 앱을 열거나 저장할 때 다시 */
  async sync() {
    if (this.link().status !== 'ok') return;
    if (this.busy) { this.soon(); return; }
    this.busy = true;
    try {
      const sent = lsGet('gym.sent', {}), out = [];
      for (const x of this.items()) {
        const k = x.kind + '/' + x.id, h = (await sha256(new TextEncoder().encode(JSON.stringify(x.data)))).slice(0, 16);
        if (sent[k] !== h) out.push([k, h, x]);
      }
      while (out.length) {
        const part = out.splice(0, 10);
        await this.rpc('gym_put', { p_items: part.map((p) => p[2]) });
        part.forEach(([k, h]) => { sent[k] = h; });
        localStorage.setItem('gym.sent', JSON.stringify(sent));
      }
      this.setLink({ status: 'ok', at: Date.now() });
    } catch (e) {
      log.warn('backup', e);
      if (e.status === 401 || e.status === 403) this.setLink({ status: 'cut' });
    } finally { this.busy = false; }
  },
  /** 연결 번호를 받아 화면에 띄우고 PC 승인을 기다림 */
  async ask() {
    try {
      const key = [...crypto.getRandomValues(new Uint8Array(32))].map((b) => b.toString(16).padStart(2, '0')).join('');
      const code = await this.rpc('gym_pair_request', { p_hash: await sha256(new TextEncoder().encode(key)) });
      localStorage.setItem('gym.key', key); localStorage.removeItem('gym.sent');
      this.setLink({ status: 'wait', code, at: Date.now() });
      this.wait();
    } catch (e) { log.warn('pair', e); toast('번호를 못 받았어요. 인터넷 연결을 확인해 주세요'); }
  },
  wait() {
    clearInterval(this.poll);
    this.poll = setInterval(async () => {
      const l = this.link();
      if (l.status !== 'wait') { clearInterval(this.poll); return; }
      if (document.visibilityState !== 'visible') return;
      const role = await this.rpc('gym_role').catch(() => null);
      if (role === 'phone') {
        clearInterval(this.poll); this.setLink({ status: 'ok' });
        try { await this.pull(this.fresh()); } catch (e) { log.warn('pull', e); }
        this.sync();
      } else if (Date.now() - l.at > 10 * 60e3) this.setLink({});
    }, 4000);
  },
  /**
   * 백업을 가져옴. 기록은 폰에 없는 것만 더하고, 무게·메모·설정은 whole 일 때만 백업 값으로 바꿈(바꾸기 전 값은 gym.profile.prev).
   * @param {boolean} whole
   */
  async pull(whole) {
    const rows = await this.rpc('gym_get'), logs = lsGet('gym.logs', []), had = new Set(logs.map((l) => String(l.id)));
    const add = rows.filter((r) => r.kind === 'log' && r.data && r.data.ts && !had.has(r.id)).map((r) => r.data);
    localStorage.setItem('gym.logs', JSON.stringify(logs.concat(add).sort((a, b) => b.ts - a.ts)));
    rows.filter((r) => r.kind === 'photo' && !localStorage.getItem('gym.photo.' + r.id)).forEach((r) => localStorage.setItem('gym.photo.' + r.id, r.data));
    const p = rows.find((r) => r.kind === 'profile');
    if (whole && p && p.data && p.data.machines) {
      localStorage.setItem('gym.profile.prev', JSON.stringify(Store.profile));
      Store.profile = Object.assign(structuredClone(DEFAULT_PROFILE), p.data);
      Store.cacheLocal();
    }
    if (!S.active) renderHome();
    return add.length;
  },
  line() {
    const l = this.link(), d = l.at && new Date(l.at);
    $('bkLine').textContent = l.status === 'ok' ? '기록 백업 켜짐' + (d ? ' · 마지막 ' + (d.getMonth() + 1) + '/' + d.getDate() + ' ' + String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0') : '')
      : l.status === 'wait' ? '연결 번호 ' + l.code + ' · PC에서 폰연결.bat을 열고 이 번호를 넣어 주세요(10분 안)'
        : l.status === 'cut' ? '기록 백업이 끊겼어요. 다시 켜 주세요' : '기록이 이 폰에만 있어요';
    $('bkOn').hidden = l.status === 'ok'; $('bkOn').textContent = l.status === 'wait' ? '번호 다시 받기' : '기록 백업 켜기';
    $('bkGet').hidden = l.status !== 'ok';
  },
  init() {
    $('bkOn').addEventListener('click', () => this.ask());
    $('bkGet').addEventListener('click', async () => {
      if (!confirm('무게·메모를 마지막 백업 값으로 바꿀까요? 폰에 있는 기록은 지워지지 않아요.')) return;
      try { const n = await this.pull(true); toast('불러옴 · 없던 기록 ' + n + '개 추가'); } catch (e) { log.warn('pull', e); toast('불러오기 실패: 인터넷 연결을 확인해 주세요'); }
    });
    this.line();
    if (this.link().status === 'wait') this.wait();
    this.soon();
    window.addEventListener('online', () => this.soon());
  },
};

/** 그림·음성 전부를 폰에 받아 둠. 앱이 업데이트돼도 안 지우고, 내용이 바뀐 파일만 다시 받음(목록은 build.py 가 만드는 media.json) */
const Media = {
  have: { files: {}, total: 0 }, busy: false,
  line() {
    const n = Object.keys(this.have.files).length, t = this.have.total;
    $('mdLine').textContent = !window.caches ? '' : t && n >= t ? '그림·음성 폰에 저장됨 · 인터넷 없이도 나옴' : '그림·음성 폰에 저장 중 ' + (t ? Math.floor((n / t) * 100) : 0) + '% · 와이파이에서 앱을 켜 두세요';
  },
  async sync() {
    if (!window.caches || this.busy) return;
    this.busy = true;
    try {
      const c = await caches.open('gym-media'), old = await c.match('have.json');
      if (old) this.have = await old.json();
      this.line();
      const res = await fetch('media.json?dl=' + Date.now());
      if (!res.ok) throw new Error('media.json ' + res.status);
      const want = await res.json(), files = this.have.files;
      const keep = () => c.put('have.json', new Response(JSON.stringify(this.have)));
      for (const p of Object.keys(files)) if (!(p in want)) { await c.delete(p); delete files[p]; }
      // 바뀐 파일은 저장된 수에서 빼고 다시 셈(옛 그림은 새 것을 받을 때까지 그대로 보임)
      const todo = Object.keys(want).filter((p) => files[p] !== want[p]);
      todo.forEach((p) => { delete files[p]; });
      this.have.total = Object.keys(want).length;
      // 새 버전이 깔리는 중이면 멈춤: 계속 받고 있으면 옛 버전이 안 물러나 새 버전 적용이 밀림
      const reg = await navigator.serviceWorker?.getRegistration(), hold = () => !!(reg && (reg.installing || reg.waiting));
      let n = 0, bad = 0;
      const one = async () => {
        while (todo.length && bad < 20 && !hold()) {
          const p = todo.shift();
          try {
            const r = await fetch(p + '?dl=' + want[p]), b = await r.arrayBuffer();
            if (!r.ok || (await sha256(b)).slice(0, 8) !== want[p]) { bad++; continue; }
            await c.put(p, new Response(b, { headers: { 'Content-Type': r.headers.get('Content-Type') || '' } }));
            files[p] = want[p];
            if (++n % 25 === 0) { await keep(); this.line(); }
          } catch (e) { bad++; log.warn('media', p, e); }
        }
      };
      await Promise.all([one(), one(), one(), one()]);
      await keep();
      if (hold()) setTimeout(() => this.sync(), 2000);
    } catch (e) { log.warn('media', e); }
    this.busy = false; this.line();
  },
  init() {
    navigator.storage?.persist?.().catch(() => {});  // 폰 공간이 모자랄 때 브라우저가 마음대로 지우지 않게
    this.line(); this.sync();
    const again = () => { if (Object.keys(this.have.files).length < (this.have.total || 1)) this.sync(); };
    window.addEventListener('online', again);
    document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') again(); });
  },
};
