function drawWrapped(ctx, text, x, y, maxW, lineH, center) {
  const words = String(text || '').split(' ');
  let line = '', cy = y, lines = 0;
  for (let i = 0; i < words.length; i++) {
    const test = line ? line + ' ' + words[i] : words[i];
    if (ctx.measureText(test).width > maxW && line) {
      ctx.fillText(line, x, cy);
      line = words[i];
      cy += lineH;
      lines++;
    } else {
      line = test;
    }
  }
  if (line) { ctx.fillText(line, x, cy); lines++; }
  return Math.max(1, lines);
}
document.body.style.cssText = 'margin:0;font-family:system-ui;background:#f1f5f9;color:#0f172a;display:flex;height:100vh;overflow:hidden';
function el(tag, css, parent, txt) {
  const e = document.createElement(tag);
  if (css) e.style.cssText = css;
  if (txt) e.textContent = txt;
  if (parent) parent.appendChild(e);
  return e;
}
const left = el('div', 'flex:1;position:relative;cursor:grab', document.body);
const topBar = el('div', 'position:absolute;top:12px;left:16px;background:rgba(255,255,255,.95);border:1px solid #cbd5e1;padding:8px 14px;border-radius:10px;font-size:13px', left);
const a1 = el('a', 'color:#0284c7;text-decoration:none;font-weight:700', topBar, '← Пульт'); a1.href = '/ui';
el('span', '', topBar, ' | ');
const a2 = el('a', 'color:#0284c7;text-decoration:none;font-weight:700', topBar, '4D-Сфера'); a2.href = '/ui/world4d';
el('b', '', topBar, ' | COL (Со-Ло): Конструктор ДРАКОН ');
const modeBtn = el('button', 'background:#0284c7;color:#fff;border:none;border-radius:6px;padding:4px 10px;font-weight:700;cursor:pointer;margin-left:8px;font-size:12px', topBar, '2D-Верстак ветки');
modeBtn.addEventListener('click', () => { viewMode = viewMode === '4d' ? '2d' : '4d'; modeBtn.textContent = viewMode === '4d' ? '2D-Верстак ветки' : '4D-Дерево'; });
const emptyHint = el('div', 'position:absolute;top:45%;left:50%;transform:translate(-50%,-50%);text-align:center;color:#64748b;pointer-events:none;font-size:14px', left, 'Светлое 4D-поле готово — нажмите «Схема проекта» справа или добавьте свой блок');
const cv = el('canvas', 'width:100%;height:100%;display:block', left);
const ctx = cv.getContext('2d');
const right = el('div', 'width:410px;background:#fff;border-left:1px solid #cbd5e1;padding:12px;overflow-y:auto;display:flex;flex-direction:column;gap:9px', document.body);
function box() { return el('div', 'background:#f8fafc;border:1px solid #cbd5e1;border-radius:9px;padding:10px', right); }
function btn(p, txt, bg, fn) {
  const b = el('button', 'background:' + bg + ';color:#fff;border:none;border-radius:6px;padding:7px 9px;font-weight:600;cursor:pointer;width:100%;margin-top:4px;font-size:12px', p, txt);
  b.addEventListener('click', fn);
  return b;
}
function inp(p, ph) {
  const i = el('input', 'width:100%;box-sizing:border-box;background:#fff;color:#0f172a;border:1px solid #cbd5e1;border-radius:6px;padding:6px 8px;font-size:12px;margin-bottom:5px', p);
  i.placeholder = ph;
  return i;
}
let viewMode = '4d';
let W = 0, H = 0, yaw = 0.42, pitch = 0.16, zoom = 1.12, spread = 1.38, drag = false, lx = 0, ly = 0;
let nodes = [], edges = [], sel = null, linkFrom = null, pulseT = 0, activeRunId = '';
function rsz() { W = cv.width = left.clientWidth; H = cv.height = left.clientHeight; }
window.addEventListener('resize', rsz); rsz();
cv.addEventListener('mousedown', e => { drag = true; lx = e.clientX; ly = e.clientY; });
window.addEventListener('mouseup', () => drag = false);
window.addEventListener('mousemove', e => {
  if (!drag) return;
  if (viewMode === '2d') { pan2x += (e.clientX - lx); pan2y += (e.clientY - ly); } else { yaw += (e.clientX - lx) * 0.007; pitch = Math.max(-1.35, Math.min(1.35, pitch + (e.clientY - ly) * 0.007)); }
  lx = e.clientX; ly = e.clientY;
});
cv.addEventListener('wheel', e => { e.preventDefault(); zoom = Math.max(0.35, Math.min(7, zoom * (e.deltaY > 0 ? 0.9 : 1.12))); }, { passive: false });

const b1 = box();
el('div', 'font-size:11px;font-weight:700;color:#1e3a8a;margin-bottom:4px', b1, 'Быстрые действия конструктора:');
const row1 = el('div', 'display:flex;gap:5px', b1);
const statusOut = el('div', 'font-size:11px;color:#047857;margin-top:4px;font-weight:600', b1);
btn(row1, 'Схема проекта', '#7c3aed', async () => { await fetch('/api/col/preset_project', { method: 'POST' }); await loadField(); });
btn(row1, 'OpenSCAD .stl', '#0284c7', async () => { const r = await fetch('/api/col/export_scad', { method: 'POST' }); const d = await r.json(); statusOut.textContent = 'Отлито: ' + (d.stl || d.scad); });
btn(row1, 'Скачать JSON', '#059669', () => { const a = document.createElement('a'); a.href = 'data:application/json;charset=utf-8,' + encodeURIComponent(JSON.stringify({ nodes, edges }, null, 2)); a.download = 'col_4d.json'; a.click(); });

const b2 = box();
el('div', 'font-size:11px;font-weight:700;color:#1e3a8a;margin-bottom:4px', b2, 'Добавить икону / кубик в 4D:');
const selKind = el('select', 'width:100%;padding:6px;border:1px solid #cbd5e1;border-radius:6px;margin-bottom:5px;font-size:12px', b2);
[['cell','Ячейка БД (Кубик)'],['desk','Лист-Стол'],['action','Действие (Шампур)'],['question','Вопрос-Развилка'],['dept','Отдел / Ветка'],['shop','Цех / Ствол'],['star','Звезда Проекта'],['conglomerate','Над-Звезда (Конгломерат)']].forEach(o => { const opt = el('option', '', selKind, o[1]); opt.value = o[0]; });
selKind.value = 'action';
const selTier = el('select', 'width:100%;padding:6px;border:1px solid #cbd5e1;border-radius:6px;margin-bottom:5px;font-size:12px', b2);
[['1','Ярус 1 — Почва / Ячейки (W=-0.8)'],['2','Ярус 2 — Листья-Столы (W=-0.4)'],['3','Ярус 3 — Ветки-Отделы (W=0.0)'],['4','Ярус 4 — Скелетные Цеха (W=+0.4)'],['5','Ярус 5 — Звезда Проекта (W=+0.8)'],['6','Ярус 6 — Над-Звезда (W=+1.2)']].forEach(o => { const opt = el('option', '', selTier, o[1]); opt.value = o[0]; });
selTier.value = '3';
const inTitle = inp(b2, 'Название узла / иконы');
const inExp = inp(b2, 'Смысл, условие или связь с базой');
btn(b2, '+ Поставить в 4D-поле', '#059669', async () => {
  const r = await fetch('/api/col/node/add', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ kind: selKind.value, tier: parseInt(selTier.value, 10), title: inTitle.value || 'Новый блок', explain: inExp.value || 'Логика блока', parent_id: sel ? sel.id : '' }) });
  const d = await r.json(); inTitle.value = ''; inExp.value = ''; await loadField(); if (d.node) pick(d.node.id);
});
const row2 = el('div', 'display:flex;gap:5px', b2);
btn(row2, 'Укладка ДРАКОН-4D', '#0284c7', async () => { await fetch('/api/col/layout', { method: 'POST' }); await loadField(); });
btn(row2, 'Пуск импульса', '#d97706', async () => {
  const r = await fetch('/api/col/run', { method: 'POST' }); const d = await r.json(); const seq = d.sequence || [];
  for (let i = 0; i < seq.length; i++) { activeRunId = seq[i].id; statusOut.textContent = 'Шаг ' + (i + 1) + '/' + seq.length + ': ' + seq[i].title; await new Promise(res => setTimeout(res, 450)); }
  activeRunId = ''; statusOut.textContent = 'Проход завершён (' + seq.length + ' узлов)';
});
const cardBox = box(); cardBox.style.display = 'none'; cardBox.style.borderColor = '#0284c7';
const cTitle = el('div', 'font-size:12px;font-weight:700;color:#0f172a', cardBox);
const cExp = el('div', 'font-size:11px;color:#334155;margin-top:3px', cardBox);
const cMeta = el('div', 'font-size:11px;color:#0284c7;margin-top:3px', cardBox);
const row3 = el('div', 'display:flex;gap:5px;margin-top:5px', cardBox);
btn(row3, 'Связь: Шампур', '#059669', () => { if (sel) { linkFrom = { id: sel.id, branch: 'shampur' }; statusOut.textContent = 'Выберите целевой узел в списке...'; } });
btn(row3, 'Отвод вправо', '#d97706', () => { if (sel) { linkFrom = { id: sel.id, branch: 'risk_right' }; statusOut.textContent = 'Выберите целевой узел для отвода...'; } });
const cSteps = el('div', 'margin-top:5px', cardBox);
const inStep = inp(cardBox, 'Внутренний шаг блок-схемы узла...'); inStep.style.marginTop = '5px';
const row4 = el('div', 'display:flex;gap:5px', cardBox);
btn(row4, '+ Шаг внутрь', '#0284c7', async () => { if (!sel || !inStep.value) return; await fetch('/api/col/node/step', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: sel.id, step: inStep.value }) }); inStep.value = ''; await loadField(); });
btn(row4, 'Удалить узел', '#e11d48', async () => { if (!sel) return; await fetch('/api/col/node/del', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: sel.id }) }); sel = null; cardBox.style.display = 'none'; await loadField(); });
const b3 = box();
const cntLbl = el('div', 'font-size:11px;font-weight:700;color:#1e3a8a;margin-bottom:4px', b3, 'Узлы на холсте (0):');
const listBox = el('div', 'max-height:210px;overflow-y:auto', b3);
async function pick(id) {
  if (linkFrom && linkFrom.id !== id) {
    await fetch('/api/col/edge/add', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ src: linkFrom.id, dst: id, branch: linkFrom.branch }) });
    linkFrom = null; statusOut.textContent = 'Связь добавлена'; await loadField();
  }
  sel = nodes.find(x => x.id === id); if (!sel) return;
  cardBox.style.display = 'block'; cTitle.textContent = sel.title + ' [' + sel.kind + ']'; cExp.textContent = sel.explain;
  cMeta.textContent = 'Ярус ' + sel.tier + ' | 4D: (' + sel.x + ', ' + sel.y + ', ' + sel.z + ', W=' + sel.w + ') | KAN #' + sel.kan_node;
  cSteps.innerHTML = '';
  (sel.schema_steps || []).forEach((st, idx) => { el('div', 'padding:4px 7px;margin-top:3px;border-left:3px solid #059669;background:#fff;font-size:11px', cSteps, (idx + 1) + '. ' + st); });
}
async function loadField() {
  const r = await fetch('/api/col/field'); const d = await r.json(); nodes = d.nodes || []; edges = d.edges || [];
  cntLbl.textContent = 'Узлы на холсте (' + nodes.length + ' / связей ' + edges.length + '):';
  emptyHint.style.display = nodes.length === 0 ? 'block' : 'none'; listBox.innerHTML = '';
  nodes.forEach(n => { const it = el('div', 'background:#fff;border:1px solid #cbd5e1;border-radius:6px;padding:6px;margin-top:4px;font-size:11px;cursor:pointer', listBox, 'Ярус ' + n.tier + ' | ' + n.title); it.addEventListener('click', () => pick(n.id)); });
  if (sel) pick(sel.id);
}
function proj(x, y, z) {
  const sx3 = x * spread, sz3 = z * spread, cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
  const x1 = sx3 * cy - sz3 * sy, z1 = sx3 * sy + sz3 * cy, y2 = y * cp - z1 * sp, z2 = y * sp + z1 * cp;
  const d = 3.1 / (z2 + 3.2), sc = Math.min(W, H) * 0.42 * zoom;
  return { sx: W * 0.5 + x1 * d * sc, sy: H * 0.56 - y2 * d * sc, d: d, z: z2 };
}
let pan2x = 0, pan2y = 0;
function draw2DWorkbench() {
  pulseT = (pulseT + 0.014) % 1;
  ctx.fillStyle = '#ffffff'; ctx.fillRect(0, 0, W, H);
  ctx.strokeStyle = 'rgba(148,163,184,0.22)'; ctx.lineWidth = 1;
  for (let x = 30; x < W; x += 30) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke(); }
  for (let y = 30; y < H; y += 30) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke(); }
  const pos2 = {};
  const tierRow = { 1: 0, 2: 0, 3: 0, 4: 0, 5: 0, 6: 0 };
  const tierY = { 6: 75, 5: 155, 4: 245, 3: 350, 2: 475, 1: 585 };
  nodes.forEach(n => {
    const t = n.tier || 3;
    const col = tierRow[t] || 0;
    tierRow[t] = col + 1;
    const isRisk = edges.some(e => e.dst === n.id && e.branch === 'risk_right');
    const nx = 145 + col * 245 + (isRisk ? 45 : 0) + pan2x;
    const ny = (tierY[t] || 320) + (isRisk ? 38 : 0) + pan2y;
    pos2[n.id] = { sx: nx, sy: ny };
  });
  edges.forEach(e => {
    const a = pos2[e.src], b = pos2[e.dst]; if (!a || !b) return;
    ctx.strokeStyle = e.branch === 'risk_right' ? '#d97706' : '#059669';
    ctx.lineWidth = 2.0;
    const midY = (a.sy + b.sy) * 0.5;
    ctx.beginPath(); ctx.moveTo(a.sx, a.sy); ctx.lineTo(a.sx, midY); ctx.lineTo(b.sx, midY); ctx.lineTo(b.sx, b.sy); ctx.stroke();
    ctx.fillStyle = e.branch === 'risk_right' ? '#d97706' : '#059669';
    ctx.beginPath(); ctx.arc(a.sx + (b.sx - a.sx) * pulseT, a.sy + (b.sy - a.sy) * pulseT, 3.2, 0, 6.28); ctx.fill();
  });
  nodes.forEach(n => {
    const p = pos2[n.id]; if (!p) return;
    const isS = sel && sel.id === n.id, isRun = activeRunId === n.id;
    ctx.strokeStyle = isRun ? '#0284c7' : (isS ? '#d97706' : '#059669');
    ctx.fillStyle = n.kind === 'star' || n.kind === 'conglomerate' ? '#fde047' : (n.kind === 'question' ? '#fef3c7' : '#ecfdf5');
    ctx.lineWidth = isS || isRun ? 2.6 : 1.8;
    const bw = 205, bh = 44;
    if (n.kind === 'question') {
      ctx.beginPath(); ctx.moveTo(p.sx, p.sy - 26); ctx.lineTo(p.sx + 108, p.sy); ctx.lineTo(p.sx, p.sy + 26); ctx.lineTo(p.sx - 108, p.sy); ctx.closePath(); ctx.fill(); ctx.stroke();
    } else if (n.kind === 'star' || n.kind === 'conglomerate') {
      ctx.beginPath(); ctx.roundRect(p.sx - bw * 0.5, p.sy - bh * 0.5, bw, bh, 20); ctx.fill(); ctx.stroke();
    } else {
      ctx.beginPath(); ctx.rect(p.sx - bw * 0.5, p.sy - bh * 0.5, bw, bh); ctx.fill(); ctx.stroke();
    }
    ctx.fillStyle = '#0f172a'; ctx.font = 'bold 11px system-ui'; ctx.textAlign = 'center';
    drawWrapped(ctx, n.title, p.sx, p.sy - 4, 188, 12, true); ctx.textAlign = 'left';
  });
  requestAnimationFrame(draw);
}

function draw() {
  if (viewMode === '2d') { draw2DWorkbench(); return; }
  if (!drag) yaw += 0.0016; pulseT = (pulseT + 0.014) % 1;
  ctx.fillStyle = '#f1f5f9'; ctx.fillRect(0, 0, W, H); ctx.strokeStyle = 'rgba(15,23,42,0.08)'; ctx.lineWidth = 1;
  for (let i = -4; i <= 4; i++) { const g = i * 0.3, a = proj(g, -0.82, -1), b = proj(g, -0.82, 1), c = proj(-1, -0.82, g), d = proj(1, -0.82, g); ctx.beginPath(); ctx.moveTo(a.sx, a.sy); ctx.lineTo(b.sx, b.sy); ctx.moveTo(c.sx, c.sy); ctx.lineTo(d.sx, d.sy); ctx.stroke(); }
  const map = {}; nodes.forEach(n => map[n.id] = n);
  edges.forEach(e => {
    const a = map[e.src], b = map[e.dst]; if (!a || !b) return;
    const p1 = proj(a.x, a.y, a.z), p2 = proj(b.x, b.y, b.z);
    ctx.strokeStyle = e.branch === 'risk_right' ? 'rgba(217,119,6,0.85)' : 'rgba(5,150,105,0.78)';
    ctx.lineWidth = 2.0; ctx.beginPath(); ctx.moveTo(p1.sx, p1.sy); ctx.lineTo(p2.sx, p1.sy); ctx.lineTo(p2.sx, p2.sy); ctx.stroke();
    ctx.fillStyle = e.branch === 'risk_right' ? '#d97706' : '#059669';
    ctx.beginPath(); ctx.arc(p1.sx + (p2.sx - p1.sx) * pulseT, p1.sy + (p2.sy - p1.sy) * pulseT, 2.8, 0, 6.28); ctx.fill();
  });
  const projected = nodes.map(n => ({ n, p: proj(n.x, n.y, n.z) })).sort((a, b) => b.p.z - a.p.z);
  const used = [];
  projected.forEach(it => {
    const n = it.n, p = it.p, sc = Math.max(0.55, Math.min(1.6, p.d));
    ctx.strokeStyle = activeRunId === n.id ? '#0284c7' : (sel && sel.id === n.id ? '#d97706' : '#059669');
    ctx.fillStyle = n.kind === 'star' || n.kind === 'conglomerate' ? '#fde047' : (n.kind === 'question' ? '#fef3c7' : '#d1fae5');
    ctx.lineWidth = 2; ctx.beginPath(); ctx.rect(p.sx - 15 * sc, p.sy - 7 * sc, 30 * sc, 14 * sc); ctx.fill(); ctx.stroke();
    let lyPos = p.sy + 4, lxPos = p.sx + 20;
    for (let k = 0; k < used.length; k++) { if (Math.abs(used[k].x - lxPos) < 165 && Math.abs(used[k].y - lyPos) < 16) lyPos = used[k].y + 17; }
    used.push({ x: lxPos, y: lyPos });
    ctx.fillStyle = '#0f172a'; ctx.font = 'bold 11px system-ui'; if (zoom < 1.05 && n.tier < 4 && !(sel && sel.id === n.id)) return;
    const lCnt = drawWrapped(ctx, n.title, lxPos, lyPos, 235, 13, false);
    used[used.length - 1].y += (lCnt - 1) * 13;
  });
  requestAnimationFrame(draw);
}
loadField(); draw();
const bAi = box();
el('div', 'font-size:11px;font-weight:700;color:#1e3a8a;margin-bottom:4px', bAi, 'Импорт файла или сборка по команде ИИ (LFM2.5):');
const inAiCmd = inp(bAi, 'Опишите схему одной фразой (например: Цех сборки редуктора)...');
const rowAi = el('div', 'display:flex;gap:5px', bAi);
btn(rowAi, 'Собрать по команде ИИ', '#7c3aed', async () => {
  if (!inAiCmd.value) return;
  statusOut.textContent = 'ИИ LFM2.5 строит 4D-схему...';
  const r = await fetch('/api/col/ai_build', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ prompt: inAiCmd.value }) });
  const d = await r.json();
  statusOut.textContent = d.ok ? ('Собрано узлов: ' + d.count) : ('Ошибка: ' + (d.error || ''));
  inAiCmd.value = '';
  await loadField();
});
const fileInp = document.createElement('input');
fileInp.type = 'file';
fileInp.accept = '.json';
fileInp.style.display = 'none';
document.body.appendChild(fileInp);
fileInp.addEventListener('change', async () => {
  const f = fileInp.files[0];
  if (!f) return;
  const txt = await f.text();
  await fetch('/api/col/import', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: txt });
  statusOut.textContent = 'Импортировано из файла: ' + f.name;
  fileInp.value = '';
  await loadField();
});
btn(rowAi, 'Загрузить JSON', '#0284c7', () => fileInp.click());

cv.addEventListener('click', e => {
  if (viewMode !== '2d') return;
  const rect = cv.getBoundingClientRect(), mx = e.clientX - rect.left, my = e.clientY - rect.top;
  const cx = Math.max(220, (W - 410) * 0.42); let rowY = 85;
  for (let i = 0; i < nodes.length; i++) {
    const n = nodes[i], isRight = n.kind === 'question' || (i > 0 && edges.some(ed => ed.dst === n.id && ed.branch === 'risk_right'));
    const nx = isRight ? cx + 235 : cx, ny = isRight ? rowY - 58 : rowY;
    if (!isRight) rowY += 72;
    if (Math.abs(mx - nx) < 105 && Math.abs(my - ny) < 24) { pick(n.id); break; }
  }
});
