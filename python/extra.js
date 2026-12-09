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
    chest_press_machine: { work: 20 },
    lat_pulldown: { work: 25 },
    shoulder_press_machine: { work: 10, memo: '가장 가벼운 10kg. 왼쪽 어깨 앞이 아프고 오른쪽 어깨에서 소리 남 → 내릴 때 손잡이를 귀 높이에서 멈추고, 팔꿈치는 몸보다 살짝 앞에. 아프면 그 세트는 바로 중단' },
    seated_cable_row: { work: 20 },
    cable_triceps_pushdown: { work: 35 },
    crunch_machine: { work: 10, memo: '등판 각도 핀(노란 손잡이)은 위에서 2번째 칸에 꽂기' },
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
  if (!st || st.kind === 'cardio' || st.sets < 2) return;
  for (let k = 1; k <= st.sets; k++) {
    const b = document.createElement('button');
    const done = S.mode !== 'intro' && (k < S.set || (k === S.set && S.mode === 'rest'));
    const now = S.mode === 'rest' ? k === S.set + 1 : k === S.set;
    b.className = done ? 'done' : now ? 'cur' : '';
    b.textContent = (done ? '✓ ' : now && S.mode !== 'intro' ? '▶ ' : '') + setLabel(st, k) + (now && S.mode === 'rest' ? ' 다음' : '');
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
  $('orderSheet').hidden = false;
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

/* ---------- 달력: 운동한 날 표시 ---------- */
let calYM = null;
$('openCal').addEventListener('click', () => { const d = new Date(); calYM = [d.getFullYear(), d.getMonth()]; show('calendar'); renderCal(); });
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
  const list = $('calList'); list.textContent = '';
  for (let d = 1; d <= days; d++) {
    const key = ymd(new Date(y, m, d)), c = document.createElement('span'), ls = by[key] || [];
    c.textContent = d;
    if (ls.length) {
      const s = ls.reduce((a, l) => a + (l.secs || 0), 0);
      cnt++; secs += s; c.className = 'on';
      const sm = document.createElement('small'); sm.textContent = Math.round(s / 60) + '분'; c.appendChild(sm);
      ls.forEach((l) => {
        const it = document.createElement('div'); it.className = 'item';
        const t = document.createElement('div'); t.className = 't grow'; t.textContent = (m + 1) + '/' + d + ' ' + dayLabel(l.day);
        const v = document.createElement('div'); v.className = 'num'; v.style.fontSize = '22px'; v.textContent = Math.round((l.secs || 0) / 60) + '분';
        it.append(t, v); list.appendChild(it);
      });
    }
    if (key === today) c.classList.add('today');
    g.appendChild(c);
  }
  $('calSum').textContent = cnt ? '이번 달 ' + cnt + '번 · 총 ' + Math.round(secs / 60) + '분' : '이번 달 기록 없음';
}
