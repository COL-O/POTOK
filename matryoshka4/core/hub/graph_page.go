package main

// graph_page.go — живое облако смысловых связей на Canvas 2D.
// Приём Сферы (11.12.2026): раскладку считает Организм, браузер только рисует.
// Никакого WebGL/GPU: узлы берутся с /api/world4d/state (позиции уже посчитаны),
// связи — из поля links. Светлая тема, токены Матрёшки-4.

import (
	"net/http"
)

const graphHead = `<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Матрёшка-4 • Облако смысловых связей</title>
<style>
 :root{--bg:#f4f7fb;--card:#ffffff;--line:#dbe3ee;--txt:#0f172a;--dim:#64748b;--acc:#3f7994;--acc2:#0369a1;--ok:#059669;--warn:#b45309}
 *{box-sizing:border-box}
 body{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--txt);height:100vh;display:flex;flex-direction:column;overflow:hidden}
 header{display:flex;align-items:center;gap:14px;padding:9px 16px;background:var(--card);border-bottom:1px solid var(--line);flex-shrink:0}
 header b{font-size:15px;color:var(--txt)}
 header a{color:var(--acc);text-decoration:none;font-size:13px;font-weight:600}
 header .k{font-size:11.5px;color:var(--dim);margin-left:auto}
 #wrap{flex:1;display:flex;min-height:0}
 #stage{flex:1;position:relative;background:radial-gradient(circle at 50% 46%,#ffffff 0%,#eef3f9 70%,#e2e8f0 100%);cursor:grab;overflow:hidden}
 #stage:active{cursor:grabbing}
 canvas{display:block;width:100%;height:100%}
 #hud{position:absolute;top:10px;left:12px;background:rgba(255,255,255,.94);border:1px solid #cbd5e1;border-radius:9px;padding:6px 11px;font-size:11.5px;color:#1e293b}
 #hint{position:absolute;bottom:10px;left:12px;background:rgba(255,255,255,.94);border:1px solid #cbd5e1;border-radius:8px;padding:5px 10px;font-size:11px;color:#475569}
 #side{width:320px;background:var(--card);border-left:1px solid var(--line);display:flex;flex-direction:column;overflow-y:auto;flex-shrink:0}
 .c{padding:12px;border-bottom:1px solid #eef2f7}
 .c h3{margin:0 0 6px;font-size:12.5px;color:var(--acc);text-transform:uppercase;letter-spacing:.04em}
 .c .row{font-size:12px;color:#334155;margin:3px 0}
 .c .row b{color:#0f172a}
 .pill{display:inline-block;font-size:10.5px;padding:2px 7px;border-radius:999px;background:#eef6f9;color:#3f7994;border:1px solid #cfe3eb;margin:2px 3px 2px 0}
 #legend{display:flex;flex-wrap:wrap;gap:6px;font-size:11px;color:#475569}
 #legend i{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:4px}
</style></head><body>
<header>
  <b>🕸️ Облако смысловых связей</b>
  <a href="/">← Пульт</a><a href="/ui/world4d">4D-пространство</a><a href="/ui/col">Конструктор COL</a>
  <span class="k" id="stat">загрузка…</span>
</header>
<div id="wrap">
  <div id="stage">
    <canvas id="cv"></canvas>
    <div id="hud">Узлов: <b id="nNodes">0</b> • Связей: <b id="nLinks">0</b> • тик <b id="nTick">0</b></div>
    <div id="hint">Колесо — зум • ЛКМ — панорама • наведение — подсветка • клик — карточка понятия</div>
  </div>
  <div id="side">
    <div class="c"><h3>Карточка понятия</h3><div id="card" style="font-size:12px;color:#475569;">Наведите или щёлкните узел.</div></div>
    <div class="c"><h3>Слои W</h3><div id="legend"></div></div>
    <div class="c"><h3>Крупнейшие кластеры</h3><div id="clusters" style="font-size:12px;color:#475569;">—</div></div>
  </div>
</div>
<script>
const TAB_COLORS={boot_pack:'#3f7994',thought_node:'#0369a1',wisdom_library:'#059669',plan_task:'#b45309',plan_directive:'#dc2626',model_notebooks:'#7c3aed',symbiosis:'#0891b2'};
let nodes=[],links=[],byId=new Map();
let cam={x:0,y:0,k:1},hover=-1,sel=-1,drag=null;
const stage=document.getElementById('stage'),cv=document.getElementById('cv'),ctx=cv.getContext('2d');
let W=0,H=0,DPR=Math.min(window.devicePixelRatio||1,1.5);
function resize(){W=stage.clientWidth;H=stage.clientHeight;cv.width=Math.round(W*DPR);cv.height=Math.round(H*DPR);draw()}
window.addEventListener('resize',resize);
function worldToScreen(p){const s=Math.min(W,H)*0.36*cam.k;return{x:W/2+cam.x+p.x*s,y:H/2+cam.y+p.y*s}}
function draw(){
  ctx.setTransform(DPR,0,0,DPR,0,0);ctx.clearRect(0,0,W,H);
  if(!nodes.length){ctx.fillStyle='#64748b';ctx.font='13px system-ui';ctx.fillText('Ожидание данных Организма…',18,26);return}
  const s=Math.min(W,H)*0.36*cam.k;
  ctx.lineWidth=0.6;
  for(const [a,b] of links){
    const na=byId.get(a),nb=byId.get(b); if(!na||!nb)continue;
    const pe=(a===hover||b===hover||a===sel||b===sel);
    ctx.strokeStyle=pe?'rgba(63,121,148,.65)':'rgba(100,116,139,.13)';
    ctx.beginPath();ctx.moveTo(W/2+cam.x+na.pos.x*s,H/2+cam.y+na.pos.y*s);ctx.lineTo(W/2+cam.x+nb.pos.x*s,H/2+cam.y+nb.pos.y*s);ctx.stroke();
  }
  for(const n of nodes){
    const x=W/2+cam.x+n.pos.x*s,y=H/2+cam.y+n.pos.y*s;
    if(x<-20||y<-20||x>W+20||y>H+20)continue;
    const r=(2.4+n.energy*2.6)*(n.i===sel?1.9:1);
    ctx.beginPath();ctx.arc(x,y,r,0,6.2832);ctx.fillStyle=n.color;ctx.globalAlpha=(n.i===sel||n.i===hover)?1:.82;ctx.fill();ctx.globalAlpha=1;
  }
  if(hover>=0){const n=nodes[hover];if(n){const p=worldToScreen(n.pos);ctx.fillStyle='#0f172a';ctx.font='600 11.5px system-ui';ctx.fillText((n.title||'').slice(0,46),p.x+8,p.y-7)}}
}
function pick(mx,my){
  const s=Math.min(W,H)*0.36*cam.k;let best=-1,bd=14*14;
  for(const n of nodes){const x=W/2+cam.x+n.pos.x*s,y=H/2+cam.y+n.pos.y*s;const d=(x-mx)*(x-mx)+(y-my)*(y-my);if(d<bd){bd=d;best=n.i}}
  return best;
}
cv.addEventListener('mousemove',e=>{
  const r=cv.getBoundingClientRect(),mx=e.clientX-r.left,my=e.clientY-r.top;
  if(drag){cam.x+=e.movementX*DPR;cam.y+=e.movementY*DPR;draw();return}
  const h=pick(mx,my);if(h!==hover){hover=h;draw();if(h>=0)showCard(nodes[h])}
});
cv.addEventListener('mousedown',e=>{if(e.button===0)drag={x:e.clientX,y:e.clientY}});
window.addEventListener('mouseup',()=>{drag=null});
cv.addEventListener('click',e=>{const r=cv.getBoundingClientRect();const h=pick(e.clientX-r.left,e.clientY-r.top);if(h>=0){sel=h;showCard(nodes[h]);draw()}});
cv.addEventListener('wheel',e=>{e.preventDefault();const f=e.deltaY<0?1.12:0.89;cam.k=Math.max(.25,Math.min(6,cam.k*f));draw()},{passive:false});
function esc(s){return String(s==null?'':s).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]))}
function showCard(n){
  document.getElementById('card').innerHTML='<b style="color:#0f172a">'+esc((n.title||n.doc_id||'').slice(0,120))+'</b>'+
   '<div class="row">Слой: <b>'+esc(n.table)+'</b></div><div class="row">Зона: <b>'+esc(n.zone)+'</b></div>'+
   '<div class="row">Источник: <b>'+esc(n.source)+'</b></div><div class="row">Связей: <b>'+(n.links||[]).length+'</b></div>';
}
function loadLegend(){
  const seen={};for(const n of nodes)seen[n.table]=(seen[n.table]||0)+1;
  document.getElementById('legend').innerHTML=Object.keys(seen).map(t=>'<span class="pill"><i style="background:'+(TAB_COLORS[t]||'#94a3b8')+'"></i>'+t+' ('+seen[t]+')</span>').join('');
  const cl=Object.entries(seen).sort((a,b)=>b[1]-a[1]).slice(0,6);
  document.getElementById('clusters').innerHTML=cl.map(([t,c])=>'<div class="row">'+t+': <b>'+c+'</b></div>').join('');
}
async function load(){
  try{
    const r=await fetch('/api/world4d/state',{cache:'no-store'});const d=await r.json();
    const ents=d.entities||[];
    nodes=ents.map((e,i)=>({...e,i,pos:e.pos||{x:0,y:0,z:0,w:0},color:TAB_COLORS[e.table]||'#94a3b8'}));
    byId=new Map(nodes.map(n=>[n.eid,n]));
    const L=[];for(const n of nodes)for(const j of (n.links||[]))if(j>n.eid)L.push([n.eid,j]);
    links=L;
    document.getElementById('nNodes').textContent=nodes.length;
    document.getElementById('nLinks').textContent=links.length;
    document.getElementById('nTick').textContent=d.tick||0;
    document.getElementById('stat').textContent='живой • '+new Date().toLocaleTimeString('ru-RU');
    loadLegend();draw();
  }catch(e){document.getElementById('stat').textContent='нет связи с Организмом'}
}
resize();load();setInterval(load,5000);
</script></body></html>`

func registerGraphPage(mux *http.ServeMux) {
	mux.HandleFunc("GET /ui/graph", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		_, _ = w.Write([]byte(graphHead))
	})
}
