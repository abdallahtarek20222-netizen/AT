(() => {
'use strict';
const $ = (s) => document.querySelector(s);
const app = $('#app');

/* ------------------------------------------------------------------ api */
async function api(path, body) {
  const opt = body === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json', 'X-AT-Launcher': '1' }, body: JSON.stringify(body) };
  const r = await fetch(path, opt);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || ('HTTP ' + r.status));
  return j;
}

/* ---------------------------------------------------------------- icons */
const svg = (inner, vb = '0 0 48 48') => `<svg viewBox="${vb}">${inner}</svg>`;
const ICONS = {
  // generic face-button glyph (triangle, circle, cross, square) - no console logos are shipped
  sony: svg('<path d="M24 5l5.500 9.500h-11z"/><circle cx="40" cy="24" r="5"/><path d="M19.500 34.500l9 9M28.500 34.500l-9 9"/><rect x="3" y="19" width="10" height="10" rx="1"/>'),
  retro: svg('<rect x="3" y="12" width="42" height="24" rx="8"/><path d="M14 19v10M9 24h10"/><circle cx="32" cy="21" r="2.4"/><circle cx="38" cy="27" r="2.4"/>'),
  pc: svg('<rect x="5" y="7" width="38" height="25" rx="3"/><path d="M17 41h14M24 32v9"/><rect x="9" y="11" width="30" height="17" rx="1" fill="#7a5cff" fill-opacity=".55" stroke="none"/>'),
  gear: svg('<circle cx="24" cy="24" r="6"/><path d="M24 4v6M24 38v6M4 24h6M38 24h6M9.9 9.9l4.2 4.2M33.9 33.9l4.2 4.2M9.9 38.1l4.2-4.2M33.9 14.1l4.2-4.2"/>'),
  pad: svg('<path d="M14 14h20c6 0 9 5 10 14 .8 6-3 8-6 5l-4-5H14l-4 5c-3 3-6.8 1-6-5 1-9 4-14 10-14z"/><path d="M15 20v6M12 23h6"/><circle cx="32" cy="21" r="1.3"/><circle cx="36" cy="25" r="1.3"/>'),
  wifi: svg('<path d="M5 18c10-9 28-9 38 0M11 25c7-6 19-6 26 0M17 32c4-3 10-3 14 0"/><circle cx="24" cy="38" r="2" fill="#fff"/>'),
  eth: svg('<rect x="9" y="8" width="30" height="20" rx="3"/><path d="M16 28v8M24 28v8M32 28v8M12 40h24"/>'),
  off: svg('<path d="M5 18c10-9 28-9 38 0M11 25c7-6 19-6 26 0M17 32c4-3 10-3 14 0"/><path d="M8 40L40 8" stroke="#ff6a6a"/>'),
};
$('#pad-ind').innerHTML = ICONS.pad;
$('#gear-ind').innerHTML = ICONS.gear;
$('#rh-ico').innerHTML = ICONS.pad;

/* ---------------------------------------------------------------- state */
const st = {
  screen: 'home', row: 0, systems: [], sIdx: 0, recent: [], rIdx: 0, games: [], gIdx: 0, curSys: null,
  list: [], lIdx: 0, listKind: '', modal: false, running: null, confirm: null, lastExit: 0, busy: false,
};
function setScreen(s) { st.screen = s; app.dataset.screen = s; }
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

function toast(msg, err = false) {
  const t = $('#toast');
  t.textContent = msg; t.className = err ? 'err' : ''; clearTimeout(toast.h);
  toast.h = setTimeout(() => t.classList.add('hidden'), 4200);
}

/* ---------------------------------------------------------- cover cards */
const hue = (s) => { let h = 0; for (const c of s) h = (h * 31 + c.charCodeAt(0)) % 360; return h; };
function cardEl(g) {
  const h = hue(g.title);
  const c = document.createElement('div');
  c.className = 'card' + (g.favorite ? ' isfav' : '');
  c.dataset.id = g.id;
  const cv = document.createElement('div');
  cv.className = 'cv';
  cv.style.background = `linear-gradient(160deg, hsl(${h},62%,38%), hsl(${(h + 48) % 360},70%,16%))`;
  cv.textContent = g.title;
  if (g.cover) {
    const im = new Image();
    im.src = '/api/cover/' + g.id;
    im.onload = () => { cv.textContent = ''; cv.appendChild(im); };
    // no onerror needed: the placeholder is already visible
  }
  c.append(cv, Object.assign(document.createElement('div'), { className: 'shade' }),
    Object.assign(document.createElement('div'), { className: 'ct', textContent: g.title }),
    Object.assign(document.createElement('div'), { className: 'play', innerHTML: '&#9654; Play' }),
    Object.assign(document.createElement('div'), { className: 'fav', innerHTML: '&#9733;' }));
  return c;
}

/* --------------------------------------------------------------- render */
function renderSystems() {
  const box = $('#systems'); box.textContent = '';
  st.systems.forEach((s, i) => {
    const t = document.createElement('div');
    t.className = 'tile' + (s.accent === 'red' ? ' red' : '') + (s.builtin ? ' gear' : '') + (s.count === 0 && !s.builtin ? ' empty-sys' : '');
    t.innerHTML = `<div class="ti">${ICONS[s.icon] || ICONS.sony}</div><div class="tn"></div><div class="ts"></div>`;
    t.querySelector('.tn').textContent = s.name;
    t.querySelector('.ts').textContent = s.subtitle;
    t.dataset.i = i; box.appendChild(t);
  });
}
function renderRecent() {
  const box = $('#recent'); box.textContent = '';
  st.recent.forEach((g) => box.appendChild(cardEl(g)));
  $('#empty-recent').classList.toggle('hidden', st.recent.length > 0);
  $('#see-all').style.visibility = st.recent.length ? 'visible' : 'hidden';
}
function renderGrid() {
  const box = $('#grid'); box.textContent = '';
  st.games.forEach((g) => box.appendChild(cardEl(g)));
}
function renderList(boxSel, items) {
  const box = $(boxSel); box.textContent = '';
  items.forEach((it) => {
    const d = document.createElement('div');
    d.className = 'li' + (it.id === 'poweroff' || it.id === 'reboot' ? ' danger' : '');
    d.innerHTML = '<span></span><small></small>';
    d.firstChild.textContent = it.label; d.lastChild.textContent = it.desc || '';
    box.appendChild(d);
  });
}

function mark(container, idx, scroll = true) {
  [...container.children].forEach((c, i) => c.classList.toggle('sel', i === idx));
  const el = container.children[idx];
  if (el && scroll) el.scrollIntoView({ block: 'nearest', inline: 'center', behavior: 'smooth' });
  return el;
}

function refreshFocus() {
  const sysBox = $('#systems'), recBox = $('#recent');
  if (st.screen === 'home') {
    mark(sysBox, st.sIdx, st.row === 0);
    sysBox.classList.toggle('unfocused', st.row !== 0);
    mark(recBox, st.row === 1 ? st.rIdx : -1, st.row === 1);
    $('#see-all').classList.toggle('sel', st.row === 1 && st.rIdx >= st.recent.length);
    const g = st.row === 1 ? st.recent[st.rIdx] : null;
    setArt(g);
  } else if (st.screen === 'library') {
    mark($('#grid'), st.gIdx); setArt(st.games[st.gIdx]);
  } else if (st.screen === 'list') {
    mark($('#list'), st.lIdx); setArt(null);
  }
  if (st.modal) mark($('#modal-list'), st.mIdx, false);
}
function setArt(g) {
  const a = $('#art');
  if (g && g.cover) { a.style.backgroundImage = `url(/api/cover/${g.id})`; a.classList.add('on'); }
  else a.classList.remove('on');
}

/* ------------------------------------------------------------- loading */
async function loadHome() {
  const [systems, recent] = await Promise.all([api('/api/systems'), api('/api/recent')]);
  st.systems = systems; st.recent = recent;
  st.sIdx = clamp(st.sIdx, 0, systems.length - 1);
  st.rIdx = clamp(st.rIdx, 0, Math.max(recent.length, 0));
  if (!recent.length) st.row = 0;
  renderSystems(); renderRecent(); refreshFocus();
}
async function openSystem(s) {
  if (s.builtin === 'settings') return openSettings();
  st.curSys = s; st.games = await api('/api/games?system=' + s.id); st.gIdx = 0;
  $('#lib-title').textContent = s.name;
  $('#lib-count').textContent = st.games.length + (st.games.length === 1 ? ' game' : ' games');
  $('#lib-note').textContent = s.note ? s.note : (!s.installed ? 'Emulator not installed. Open Settings > Download / Update Emulators.' : '')
    + (!st.games.length ? ' No games found in ~/ROMs/' + s.id + '/' : '');
  renderGrid(); setScreen('library'); refreshFocus();
}
function openRecentAll() {
  st.curSys = null; st.games = st.recent.slice(); st.gIdx = 0;
  $('#lib-title').textContent = 'Recent Games'; $('#lib-count').textContent = st.games.length + ' games'; $('#lib-note').textContent = '';
  renderGrid(); setScreen('library'); refreshFocus();
}
async function openSettings() {
  st.list = await api('/api/settings'); st.lIdx = 0; st.listKind = 'settings';
  $('#list-title').textContent = 'Settings';
  renderList('#list', st.list); setScreen('list'); refreshFocus();
}

/* ------------------------------------------------------------- actions */
async function launch(g) {
  if (!g || st.busy) return;
  st.busy = true;
  try {
    await api('/api/launch', { id: g.id });
    showPlaying(g.title);
  } catch (e) { toast(e.message, true); }
  st.busy = false;
}
function showPlaying(title) { st.running = { title }; $('#playing-title').textContent = title; $('#playing').classList.remove('hidden'); }
async function toggleFav() {
  const g = st.screen === 'library' ? st.games[st.gIdx] : (st.screen === 'home' && st.row === 1 ? st.recent[st.rIdx] : null);
  if (!g) return;
  try {
    const r = await api('/api/favorite', { id: g.id });
    g.favorite = r.favorite;
    document.querySelectorAll(`.card[data-id="${g.id}"]`).forEach((c) => c.classList.toggle('isfav', r.favorite));
    toast(r.favorite ? 'Added to favorites' : 'Removed from favorites');
  } catch (e) { toast(e.message, true); }
}
async function runSetting(it) {
  if (it.confirm && st.confirm !== it.id) { st.confirm = it.id; toast(`Press A again to ${it.label.toLowerCase()}`); return; }
  st.confirm = null;
  try {
    const r = await api('/api/action', { id: it.id });
    if (r.message) toast(r.message); else showPlaying(it.label);
  } catch (e) { toast(e.message, true); }
}
function openMenu() {
  st.modal = true; st.mIdx = 0;
  st.menu = [
    { label: 'Home', fn: async () => { closeMenu(); setScreen('home'); await loadHome(); } },
    { label: 'Favorites', fn: async () => { closeMenu(); const f = await api('/api/favorites'); st.curSys = null; st.games = f; st.gIdx = 0;
        $('#lib-title').textContent = 'Favorites'; $('#lib-count').textContent = f.length + ' games'; $('#lib-note').textContent = '';
        renderGrid(); setScreen('library'); refreshFocus(); } },
    { label: 'Rescan Games', fn: async () => { closeMenu(); await api('/api/rescan', {}); await loadHome(); toast('Library refreshed'); } },
    { label: 'Settings', fn: () => { closeMenu(); openSettings(); } },
  ];
  $('#modal-title').textContent = 'Menu'; renderList('#modal-list', st.menu);
  $('#modal').classList.remove('hidden'); refreshFocus();
}
function closeMenu() { st.modal = false; $('#modal').classList.add('hidden'); }

/* --------------------------------------------------------------- input */
function press(k) {
  if (st.running) return;
  if (st.modal) {
    if (k === 'up') st.mIdx = clamp(st.mIdx - 1, 0, st.menu.length - 1);
    else if (k === 'down') st.mIdx = clamp(st.mIdx + 1, 0, st.menu.length - 1);
    else if (k === 'a') st.menu[st.mIdx].fn();
    else if (k === 'b' || k === 'start') closeMenu();
    return refreshFocus();
  }
  if (k === 'start') return openMenu();
  if (st.screen === 'home') return pressHome(k);
  if (st.screen === 'library') return pressLib(k);
  if (st.screen === 'list') return pressList(k);
}
function pressHome(k) {
  const n = st.systems.length, m = st.recent.length;
  if (st.row === 0) {
    if (k === 'left') st.sIdx = clamp(st.sIdx - 1, 0, n - 1);
    else if (k === 'right') st.sIdx = clamp(st.sIdx + 1, 0, n - 1);
    else if (k === 'lb') st.sIdx = clamp(st.sIdx - 1, 0, n - 1);
    else if (k === 'rb') st.sIdx = clamp(st.sIdx + 1, 0, n - 1);
    else if (k === 'down' && m) st.row = 1;
    else if (k === 'a') openSystem(st.systems[st.sIdx]);
  } else {
    if (k === 'left') st.rIdx = clamp(st.rIdx - 1, 0, m);
    else if (k === 'right') st.rIdx = clamp(st.rIdx + 1, 0, m);
    else if (k === 'up') st.row = 0;
    else if (k === 'a') { if (st.rIdx >= m) openRecentAll(); else launch(st.recent[st.rIdx]); }
    else if (k === 'y') toggleFav();
  }
  refreshFocus();
}
function cols() {
  const g = $('#grid'), c = g.children;
  if (c.length < 2) return 1;
  const top = c[0].offsetTop; let n = 0;
  while (n < c.length && c[n].offsetTop === top) n++;
  return Math.max(n, 1);
}
function pressLib(k) {
  const n = st.games.length, c = cols();
  if (k === 'b') { setScreen('home'); loadHome(); return; }
  if (!n) return;
  if (k === 'left') st.gIdx = clamp(st.gIdx - 1, 0, n - 1);
  else if (k === 'right') st.gIdx = clamp(st.gIdx + 1, 0, n - 1);
  else if (k === 'up') st.gIdx = clamp(st.gIdx - c, 0, n - 1);
  else if (k === 'down') st.gIdx = clamp(st.gIdx + c, 0, n - 1);
  else if (k === 'lb') st.gIdx = clamp(st.gIdx - c * 3, 0, n - 1);
  else if (k === 'rb') st.gIdx = clamp(st.gIdx + c * 3, 0, n - 1);
  else if (k === 'a') launch(st.games[st.gIdx]);
  else if (k === 'y') toggleFav();
  refreshFocus();
}
function pressList(k) {
  const n = st.list.length;
  if (k === 'b') { setScreen('home'); st.confirm = null; loadHome(); return; }
  if (k === 'up') st.lIdx = clamp(st.lIdx - 1, 0, n - 1);
  else if (k === 'down') st.lIdx = clamp(st.lIdx + 1, 0, n - 1);
  else if (k === 'a') runSetting(st.list[st.lIdx]);
  if (k === 'up' || k === 'down') st.confirm = null;
  refreshFocus();
}

const KEYS = { ArrowUp: 'up', ArrowDown: 'down', ArrowLeft: 'left', ArrowRight: 'right', Enter: 'a', ' ': 'a', Escape: 'b', Backspace: 'b',
  m: 'start', M: 'start', F1: 'start', Tab: 'start', f: 'y', F: 'y', y: 'y', PageUp: 'lb', PageDown: 'rb', q: 'lb', e: 'rb' };
addEventListener('keydown', (ev) => { const k = KEYS[ev.key]; if (k) { ev.preventDefault(); press(k); } });

/* gamepad (standard mapping): A=0 B=1 X=2 Y=3 LB=4 RB=5 Back=8 Start=9 dpad=12..15 */
const held = {};
const REPEAT = new Set(['up', 'down', 'left', 'right']);
function pollPad(t) {
  const pads = (navigator.getGamepads ? navigator.getGamepads() : []) || [];
  const cur = {}; let any = false;
  for (const p of pads) {
    if (!p) continue; any = true;
    const b = (i) => !!(p.buttons[i] && p.buttons[i].pressed), ax = (i) => p.axes[i] || 0;
    const m = { up: b(12) || ax(1) < -0.6, down: b(13) || ax(1) > 0.6, left: b(14) || ax(0) < -0.6, right: b(15) || ax(0) > 0.6,
      a: b(0), b: b(1), y: b(3) || b(2), start: b(9), lb: b(4), rb: b(5) };
    for (const k in m) if (m[k]) cur[k] = true;
  }
  $('#pad-ind').classList.toggle('off', !any);
  for (const k of Object.keys(held)) if (!cur[k]) delete held[k];
  for (const k in cur) {
    const h = held[k];
    if (!h) { held[k] = { next: t + 380 }; press(k); }
    else if (REPEAT.has(k) && t >= h.next) { h.next = t + 110; press(k); }
  }
  requestAnimationFrame(pollPad);
}
requestAnimationFrame(pollPad);

/* ---------------------------------------------------- status / clock */
function tick() {
  const d = new Date();
  $('#clock').textContent = String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0');
}
async function poll() {
  try {
    const s = await api('/api/status');
    $('#ver').textContent = s.version;
    $('#net-ind').innerHTML = s.network === 'ethernet' ? ICONS.eth : (s.network === 'offline' ? ICONS.off : ICONS.wifi);
    if (s.running) { if (!st.running) showPlaying(s.running.title); }
    else if (st.running) {
      st.running = null; $('#playing').classList.add('hidden');
      loadHome().catch(() => {});
    }
    const le = s.last_exit;
    if (le && le.seq !== st.lastExit) {
      if (le.failed) toast(`${le.title} exited with an error (code ${le.code}). See ~/.cache/at-gaming/last-launch.log`, true);
      st.lastExit = le.seq;
    }
  } catch (e) { /* backend restarting */ }
}
// Optional custom hero artwork: put hero.jpg/png/webp in ~/.config/at-gaming/ (or /opt/at-gaming/launcher/).
{
  const im = new Image();
  im.onload = () => { const h = $('#hero-art'); h.style.backgroundImage = 'url(/api/hero)'; h.classList.add('on'); };
  im.src = '/api/hero';
}
setInterval(tick, 5000); tick();
setInterval(poll, 1500); poll();
loadHome().catch((e) => toast('Backend not reachable: ' + e.message, true));
})();
