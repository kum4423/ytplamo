'use strict';
const $ = (id) => document.getElementById(id);
let shown = false;
async function poll() {
  try {
    const d = await (await fetch('/api/now', { headers: { 'X-Koemoji': '1' } })).json();
    if (d.text) shown = true;
    $('hint').hidden = shown;
    $('t').textContent = d.text;
    $('o').textContent = d.orig;
    document.body.style.fontSize = d.fontSize * Math.min(2, Math.max(0.7, innerWidth / 800)) + 'px';
  } catch { /* 本体の終了時 */ }
  setTimeout(poll, 150);
}
$('close').onclick = () => {
  if (window.pywebview?.api) window.pywebview.api.set_subtitle_window(false);
  else window.close();
};
poll();
