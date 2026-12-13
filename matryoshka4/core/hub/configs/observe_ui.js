document.body.style.cssText = 'margin:0;font-family:system-ui;background:#f1f5f9;color:#0f172a;display:flex;flex-direction:column;height:100vh;overflow:hidden';
function el(tag, css, parent, txt) {
  const e = document.createElement(tag);
  if (css) e.style.cssText = css;
  if (txt) e.textContent = txt;
  if (parent) parent.appendChild(e);
  return e;
}
const topBar = el('div', 'background:#fff;border-bottom:1px solid #cbd5e1;padding:10px 18px;display:flex;align-items:center;justify-content:space-between;gap:12px', document.body);
const nav = el('div', 'font-size:13px', topBar);
const a1 = el('a', 'color:#0284c7;text-decoration:none;font-weight:700', nav, '← Пульт'); a1.href = '/ui';
el('span', '', nav, ' | ');
const a2 = el('a', 'color:#0284c7;text-decoration:none;font-weight:700', nav, 'COL 4D'); a2.href = '/ui/col';
el('span', '', nav, ' | ');
const a3 = el('a', 'color:#0284c7;text-decoration:none;font-weight:700', nav, '4D-Сфера'); a3.href = '/ui/world4d';
el('b', '', nav, ' | 🔭 Go-OpenObserve (:5080 + Модели LFM2.5 / GoKAN / NATS)');
const ramBadge = el('div', 'font-size:12px;font-weight:700;color:#047857;background:#ecfdf5;border:1px solid #a7f3d0;padding:4px 10px;border-radius:8px', topBar, 'RAM: ...');

const main = el('div', 'flex:1;display:flex;overflow:hidden;padding:12px;gap:12px', document.body);
const leftCol = el('div', 'width:330px;display:flex;flex-direction:column;gap:10px;overflow-y:auto', main);
const rightCol = el('div', 'flex:1;background:#fff;border:1px solid #cbd5e1;border-radius:10px;padding:12px;display:flex;flex-direction:column;overflow:hidden', main);

function card(p) { return el('div', 'background:#fff;border:1px solid #cbd5e1;border-radius:10px;padding:11px', p); }
const cStreams = card(leftCol);
el('div', 'font-size:12px;font-weight:700;color:#1e3a8a;margin-bottom:6px', cStreams, '📊 Канонические потоки (7 органов):');
const streamList = el('div', '', cStreams);

const cDiag = card(leftCol);
el('div', 'font-size:12px;font-weight:700;color:#6d28d9;margin-bottom:6px', cDiag, '🧠 Связка с Моделями (LFM2.5 + 40K GoKAN):');
const btnDiag = el('button', 'background:#7c3aed;color:#fff;border:none;border-radius:7px;padding:8px 10px;font-weight:600;cursor:pointer;width:100%;font-size:12px', cDiag, 'Запросить разбор состояния у Модели');
const diagOut = el('div', 'margin-top:8px;font-size:12px;color:#1e293b;background:#f8fafc;border:1px solid #e2e8f0;border-radius:7px;padding:8px;line-height:1.45;white-space:pre-wrap', cDiag, 'Нажмите кнопку выше — Главный Советник LFM2.5 прочтёт живые потоки Go-OpenObserve и даст отчёт.');

const filterRow = el('div', 'display:flex;gap:8px;margin-bottom:10px', rightCol);
let curStream = '', deepMode = false;
const qInp = el('input', 'flex:1;padding:7px 10px;border:1px solid #cbd5e1;border-radius:7px;font-size:12px', filterRow);
qInp.placeholder = 'Поиск по сообщениям, моделям, trace_id...';
const deepBtn = el('button', 'background:#e2e8f0;color:#0f172a;border:1px solid #cbd5e1;border-radius:7px;padding:7px 12px;font-weight:600;cursor:pointer;font-size:12px', filterRow, 'ОЗУ (500)');
deepBtn.addEventListener('click', () => { deepMode = !deepMode; deepBtn.textContent = deepMode ? 'Диск NDJSON' : 'ОЗУ (500)'; loadObs(); });
const refBtn = el('button', 'background:#0284c7;color:#fff;border:none;border-radius:7px;padding:7px 12px;font-weight:600;cursor:pointer;font-size:12px', filterRow, 'Обновить');
refBtn.addEventListener('click', loadObs);

const feedBox = el('div', 'flex:1;overflow-y:auto;font-family:monospace;font-size:12px', rightCol);

btnDiag.addEventListener('click', async () => {
  btnDiag.disabled = true;
  diagOut.textContent = 'Модель LFM2.5 читает потоки Go-OpenObserve...';
  try {
    const r = await fetch('/api/observe/ai_diagnose', { method: 'POST' });
    const d = await r.json();
    diagOut.textContent = d.reply || 'Нет ответа';
  } catch (e) {
    diagOut.textContent = 'Ошибка запроса: ' + e;
  }
  btnDiag.disabled = false;
  loadObs();
});

async function loadObs() {
  const url = '/api/observe/live?stream=' + encodeURIComponent(curStream) + '&q=' + encodeURIComponent(qInp.value) + (deepMode ? '&deep=1' : '');
  const r = await fetch(url);
  const d = await r.json();
  ramBadge.textContent = 'Свободно RAM: ' + (d.free_ram_mb || 0) + ' МБ | Алерт-лента: ' + ((d.alerts || []).length);
  streamList.innerHTML = '';
  const allRow = el('div', 'padding:5px 8px;border-radius:6px;cursor:pointer;font-size:12px;margin-bottom:3px;background:' + (curStream === '' ? '#e0f2fe' : '#f8fafc'), streamList, 'Все потоки (Общий эфир)');
  allRow.addEventListener('click', () => { curStream = ''; loadObs(); });
  const stMap = d.canonical_counts || d.streams_count || {};
  Object.keys(stMap).sort().forEach(k => {
    const row = el('div', 'padding:5px 8px;border-radius:6px;cursor:pointer;font-size:12px;margin-bottom:3px;display:flex;justify-content:space-between;background:' + (curStream === k ? '#e0f2fe' : '#f8fafc'), streamList);
    el('span', 'font-weight:600', row, k);
    el('span', 'color:#0284c7;font-weight:700', row, String(stMap[k]));
    row.addEventListener('click', () => { curStream = curStream === k ? '' : k; loadObs(); });
  });
  feedBox.innerHTML = '';
  const evs = (d.events || []).slice().reverse();
  evs.forEach(ev => {
    const isW = ev.level === 'WARN' || ev.level === 'ERROR';
    const row = el('div', 'padding:6px 8px;border-bottom:1px solid #f1f5f9;background:' + (isW ? '#fef3c7' : '#fff'), feedBox);
    el('span', 'color:#64748b', row, ev.time + ' ');
    el('span', 'font-weight:700;color:' + (isW ? '#b45309' : '#059669'), row, '[' + ev.stream + '] ');
    el('span', 'color:#0f172a', row, ev.message);
    if (ev.duration_ms > 0) el('span', 'color:#0284c7;font-weight:700', row, ' (' + ev.duration_ms + ' мс)');
  });
}
qInp.addEventListener('input', loadObs);
loadObs();
setInterval(loadObs, 4000);
