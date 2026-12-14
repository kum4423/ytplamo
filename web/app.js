'use strict';
const $ = (id) => document.getElementById(id);
const STATUS = {
  starting: '翻訳を準備中…',
  loading_model: 'PLaMoを読み込み中…（初回はダウンロードに時間がかかります）',
  fetching_subs: '字幕を取得中…',
  downloading_audio: '字幕が無いので音声を取得中…',
  translating: '翻訳中',
  done: '翻訳が終わりました',
};
const PLAY_ERRORS = {
  101: 'この動画は、投稿者の設定でアプリ内では再生できません',
  150: 'この動画は、投稿者の設定でアプリ内では再生できません',
  100: '動画が見つかりません（非公開または削除）',
  153: 'プレーヤーの読み込みに失敗しました（エラー153）',
};

let S;                       // 設定
let player = null, ready = false;
let vid = null, jobId = 0, got = 0, cues = [], state = { status: 'none' };
let current = null, lastTime = 0, notice = '', noticeUntil = 0;

async function api(path, body) {
  const r = await fetch(path, {
    method: body ? 'POST' : 'GET',
    headers: { 'X-Ytplamo': '1', 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await r.json();
  if (!r.ok) throw new Error(data.error || r.status);
  return data;
}
const save = (changes) => { Object.assign(S, changes); return api('/api/settings', changes).catch(() => {}); };
const flash = (text) => { notice = text; noticeUntil = Date.now() + 6000; showStatus(); };

// ---------------------------------------------------------------- 動画
function videoId(text) {
  const t = text.trim();
  if (/^[\w-]{11}$/.test(t)) return t;
  try {
    const u = new URL(/^https?:\/\//.test(t) ? t : 'https://' + t);
    const host = u.hostname.replace(/^(www|m|music)\./, '');
    let id = null;
    if (host === 'youtu.be') id = u.pathname.slice(1).split('/')[0];
    else if (host === 'youtube.com') {
      id = u.searchParams.get('v') || (u.pathname.match(/^\/(?:shorts|embed|live)\/([\w-]{11})/) || [])[1];
    }
    return /^[\w-]{11}$/.test(id || '') ? id : null;
  } catch { return null; }
}

function loadPlayerApi() {
  if (window.YT && window.YT.Player) return Promise.resolve();
  return new Promise((resolve, reject) => {
    window.onYouTubeIframeAPIReady = resolve;
    const s = document.createElement('script');
    s.src = 'https://www.youtube.com/iframe_api';
    s.onerror = () => { s.remove(); reject(new Error('YouTubeに接続できません')); };
    document.head.appendChild(s);
  });
}

async function openVideo(id) {
  vid = id;
  noticeUntil = 0;
  resetCues();
  $('empty').hidden = true;
  $('title').textContent = '';
  start();
  try { await loadPlayerApi(); } catch (e) { flash(e.message); return; }
  if (player) { if (ready) player.loadVideoById(vid); return; }
  player = new YT.Player('player', {
    videoId: vid,
    playerVars: { autoplay: 1, playsinline: 1, rel: 0, fs: 0, origin: location.origin },
    events: {
      onReady: () => { ready = true; if (player.getVideoData().video_id !== vid) player.loadVideoById(vid); },
      onError: (e) => flash(PLAY_ERRORS[e.data] || `再生できません（エラー${e.data}）`),
    },
  });
}

const now = () => (ready && player.getCurrentTime ? player.getCurrentTime() : 0);

async function start() {
  if (!vid) return;
  resetCues();
  state = { status: 'starting' };
  try {
    const r = await api('/api/start', { vid, src: S.src, target: S.target, model: S.model, mode: S.mode, t: now() });
    jobId = r.job;
  } catch (e) { state = { status: 'error', error: e.message }; }
  showStatus();
}

// ---------------------------------------------------------------- 字幕
function resetCues() {
  cues = []; got = 0; jobId = 0; current = null; lastShown = '';
  $('list').replaceChildren();
}

const clock = (t) => {
  const s = Math.floor(t), h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60;
  return (h ? `${h}:${String(m).padStart(2, '0')}` : m) + ':' + String(s % 60).padStart(2, '0');
};

function row(c) {
  const b = document.createElement('button');
  for (const [tag, text] of [['small', clock(c.s)], ['b', c.t], ['small', c.o]]) {
    const el = document.createElement(tag);
    el.textContent = text;
    b.appendChild(el);
  }
  b.onclick = () => { if (ready) { player.seekTo(c.s, true); player.playVideo(); } };
  return b;
}

function addCues(list) {
  const box = $('list');
  for (const c of list) {
    let i = cues.length;
    while (i > 0 && cues[i - 1].s > c.s) i--;
    c.el = row(c);
    box.insertBefore(c.el, cues[i] ? cues[i].el : null);
    cues.splice(i, 0, c);
  }
}

async function poll() {
  if (vid && jobId) {
    const id = vid, job = jobId;
    try {
      const d = await api(`/api/cues?v=${id}&job=${job}&after=${got}`);
      if (id === vid && job === jobId && d.job === job) {
        state = d;
        got = d.n;
        addCues(d.cues);
      }
    } catch { state = { status: 'error', error: 'アプリ内部との通信に失敗しました' }; }
    showStatus();
  }
  setTimeout(poll, 700);
}

function showStatus() {
  let text = '';
  if (Date.now() < noticeUntil) text = notice;
  else if (vid) {
    text = state.status === 'error' ? `翻訳エラー: ${state.error}` : (STATUS[state.status] || '');
    if (S.mode === 'audio') {
      if (state.status === 'downloading_audio') text = '音声を取得中…';
      if (state.status === 'translating' && !cues.length) text = '音声を文字起こし中';
    }
    if (state.status === 'translating' || state.status === 'done') {
      text += state.source === 'audio' ? '（音声から）' : '（字幕から）';
    }
  }
  if ($('status').textContent !== text) $('status').textContent = text;
}

let lastShown = '';
function tick() {
  if (!ready) return;
  const t = now();
  if (vid && Math.abs(t - lastTime) > 3) api('/api/seek', { vid, t }).catch(() => {});
  else if (vid && Math.floor(t / 10) !== Math.floor(lastTime / 10)) api('/api/seek', { vid, t }).catch(() => {});
  lastTime = t;

  const title = player.getVideoData ? player.getVideoData().title : '';
  if (title && $('title').textContent !== title) $('title').textContent = title;

  let hit = null;
  for (let i = cues.length - 1; i >= 0; i--) {
    const c = cues[i];
    if (c.s <= t) { if (t < c.e + 0.2) hit = c; if (hit || t - c.s > 30) break; }
  }
  if (hit !== current) {
    if (current) current.el.classList.remove('now');
    current = hit;
    if (hit) {
      hit.el.classList.add('now');
      const box = $('list');
      if (!box.matches(':hover')) box.scrollTop = hit.el.offsetTop - box.clientHeight / 3;
    }
  }
  renderSub();
}

function renderSub() {
  const t = current ? current.t : '', ot = current && S.bilingual ? current.o : '';
  postNow(t, ot);
  const a = detached ? '' : t, o = detached ? '' : ot;
  const size = S.fontSize * Math.min(2, Math.max(0.6, $('screen').clientWidth / 800));
  const key = `${a}\n${o}\n${size}`;
  if (key === lastShown) return place();
  lastShown = key;
  $('sub').hidden = !a;
  $('sub').style.fontSize = size + 'px';
  $('subT').textContent = a;
  $('subO').textContent = o;
  $('subO').hidden = !o;
  place();
}

// ---------------------------------------------------------------- 字幕の移動
// 位置は動画の枠を基準にした割合。0〜1 の外なら、枠の外（一覧の上や下の余白）に置かれる。
const DEFAULT_POS = { x: 0.5, y: 0.82 };
const fit = (v, size, limit) => Math.min(Math.max(v, size / 2), Math.max(size / 2, limit - size / 2));
let drag = null;

function place() {
  const el = $('sub');
  if (el.hidden) return;
  const r = $('screen').getBoundingClientRect();
  el.style.maxWidth = Math.min(innerWidth, r.width * 0.86) + 'px';
  el.style.left = fit(r.left + S.pos.x * r.width, el.offsetWidth, innerWidth) + 'px';
  el.style.top = fit(r.top + S.pos.y * r.height, el.offsetHeight, innerHeight) + 'px';
}
$('sub').addEventListener('pointerdown', (e) => {
  if (e.button !== 0) return;
  const b = $('sub').getBoundingClientRect();
  drag = { dx: e.clientX - (b.left + b.width / 2), dy: e.clientY - (b.top + b.height / 2) };
  $('sub').setPointerCapture(e.pointerId);
  document.body.classList.add('dragging');
  e.preventDefault();
});
$('sub').addEventListener('pointermove', (e) => {
  if (!drag) return;
  const r = $('screen').getBoundingClientRect(), el = $('sub');
  const cx = fit(e.clientX - drag.dx, el.offsetWidth, innerWidth);
  const cy = fit(e.clientY - drag.dy, el.offsetHeight, innerHeight);
  S.pos = { x: (cx - r.left) / r.width, y: (cy - r.top) / r.height };
  place();
});
for (const ev of ['pointerup', 'pointercancel']) {
  $('sub').addEventListener(ev, () => {
    if (!drag) return;
    drag = null;
    document.body.classList.remove('dragging');
    save({ pos: S.pos });
  });
}
const resetPos = () => { save({ pos: { ...DEFAULT_POS } }); place(); };
$('sub').addEventListener('dblclick', resetPos);
$('resetPos').onclick = resetPos;
addEventListener('resize', place);

// ---------------------------------------------------------------- 字幕の別ウィンドウ
let detached = false, sentNow = '', popup = null;
function postNow(t, o) {
  if (!detached) return;
  if (popup && popup.closed) return window.setDetached(false);
  const key = t + '\n' + o;
  if (key === sentNow) return;
  sentNow = key;
  api('/api/now', { text: t, orig: o }).catch(() => { sentNow = ''; });
}
// アプリ側からも呼ばれる（別ウィンドウが閉じられたとき）
window.setDetached = (on) => {
  detached = on;
  sentNow = '';
  lastShown = '';
  popup = on ? popup : null;
  $('detach').textContent = on ? '字幕を動画に戻す' : '字幕を別ウィンドウに';
  if (ready) renderSub();
};
$('detach').onclick = async () => {
  const on = !detached;
  try {
    if (window.pywebview?.api) await window.pywebview.api.set_subtitle_window(on);
    else if (on) popup = window.open('/sub.html', 'ytplamo-sub', 'width=800,height=150');
    else popup?.close();
    window.setDetached(on);
  } catch { flash('字幕ウィンドウを開けませんでした'); }
};

// ---------------------------------------------------------------- 操作
function applyTheme() {
  if (S.theme === 'system') delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = S.theme;
}
function applyList() {
  document.body.classList.toggle('nolist', !S.sidebar);
  $('listBtn').textContent = S.sidebar ? '字幕一覧を隠す' : '字幕一覧を表示';
}
function setWide(on) {
  if (on === document.body.classList.contains('wide')) return;
  document.body.classList.toggle('wide', on);
  $('wide').textContent = on ? '元の表示に戻す' : '大きく表示';
  window.pywebview?.api?.toggle_fullscreen();
}

$('open').onsubmit = (e) => {
  e.preventDefault();
  const id = videoId($('url').value);
  if (id) openVideo(id);
  else flash('YouTubeの動画URLを入力してください');
};
$('settingsBtn').onclick = () => {
  $('settings').hidden = !$('settings').hidden;
  $('settingsBtn').setAttribute('aria-expanded', String(!$('settings').hidden));
};
function applyMode() {
  for (const b of $('mode').children) b.setAttribute('aria-pressed', String(b.dataset.mode === S.mode));
}
for (const b of $('mode').children) {
  b.onclick = async () => {
    if (S.mode === b.dataset.mode) return;
    const saved = save({ mode: b.dataset.mode });
    applyMode();
    await saved;
    start();
  };
}
$('theme').onchange = () => { save({ theme: $('theme').value }); applyTheme(); };
for (const k of ['src', 'target', 'model']) {
  $(k).onchange = async () => { await save({ [k]: $(k).value }); start(); };
}
$('bilingual').onchange = () => save({ bilingual: $('bilingual').checked });
$('fontSize').oninput = () => { S.fontSize = Number($('fontSize').value); };
$('fontSize').onchange = () => save({ fontSize: S.fontSize });
$('listBtn').onclick = () => { save({ sidebar: !S.sidebar }); applyList(); };
$('wide').onclick = () => setWide(!document.body.classList.contains('wide'));
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') { $('settings').hidden = true; setWide(false); }
});

$('save').onclick = async () => {
  try {
    const r = await api('/api/export', { vid: vid || '' });
    flash(`保存しました${r.complete ? '' : '（翻訳済みの分のみ）'}: ${r.path}`);
  } catch (e) { flash(e.message); }
};
$('copy').onclick = async () => {
  if (!cues.length) return flash('コピーできる字幕がまだありません');
  const text = cues.map((c) => `[${clock(c.s)}] ${c.t}` + (S.bilingual ? `\n${c.o}` : '')).join('\n');
  try { await navigator.clipboard.writeText(text); }
  catch {
    const ta = Object.assign(document.createElement('textarea'), { value: text });
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand('copy');
    ta.remove();
    if (!ok) return flash('コピーできませんでした');
  }
  flash('字幕をコピーしました');
};

const ICONS = { A1: 'バイオレット', A2: 'オーシャン', A3: 'サンセット', A4: 'エメラルド', A5: 'グラファイト', A6: 'パール',
  B: 'Material', C: '翻訳バブル', D: 'ミニマル' };
function applyIcon() {
  for (const b of $('icons').children) b.setAttribute('aria-pressed', String(b.dataset.icon === S.icon));
}
for (const [key, name] of Object.entries(ICONS)) {
  const b = Object.assign(document.createElement('button'), { type: 'button', title: name });
  b.dataset.icon = key;
  b.setAttribute('aria-label', `アイコン ${key} ${name}`);
  b.append(Object.assign(document.createElement('img'), { src: `/icons/${key}.png`, alt: '' }),
    Object.assign(document.createElement('span'), { textContent: key }));
  b.onclick = () => { save({ icon: key }); applyIcon(); };
  $('icons').appendChild(b);
}

(async () => {
  S = await api('/api/settings');
  for (const k of ['theme', 'src', 'target', 'model', 'fontSize']) $(k).value = S[k];
  $('bilingual').checked = S.bilingual;
  applyTheme(); applyList(); applyMode(); applyIcon(); place();
  setInterval(tick, 150);
  poll();
})();
