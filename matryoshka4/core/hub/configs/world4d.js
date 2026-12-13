const cv=document.getElementById("c")||document.getElementById("cv"),ctx=cv.getContext("2d"),radar=document.getElementById("rd")||document.getElementById("radar"),stEl=document.getElementById("tk")||document.getElementById("st");
let W=0,H=0,yaw=0.55,pitch=0.28,zoom=1.0,panX=0,panY=0,spin=true,drag=0,lx=0,ly=0;
let ents=[],cols=[],dtree=[],timeT=5,sel=null,cadRadius=18,cadHeight=12;
function rsz(){W=cv.width=window.innerWidth;H=cv.height=window.innerHeight;}
window.addEventListener("resize",rsz);rsz();
cv.addEventListener("mousedown",e=>{drag=e.button===2?2:1;lx=e.clientX;ly=e.clientY;});
window.addEventListener("mouseup",()=>drag=0);
cv.addEventListener("contextmenu",e=>e.preventDefault());
window.addEventListener("mousemove",e=>{if(!drag)return;const dx=e.clientX-lx,dy=e.clientY-ly;lx=e.clientX;ly=e.clientY;if(drag===1){yaw+=dx*0.006;pitch=Math.max(-1.45,Math.min(1.45,pitch+dy*0.006));}else{panX+=dx;panY+=dy;}});
cv.addEventListener("wheel",e=>{e.preventDefault();zoom=Math.max(0.25,Math.min(14,zoom*(e.deltaY>0?0.9:1.12)));},{passive:false});
function proj(x,y,z){const cy=Math.cos(yaw),sy=Math.sin(yaw),cp=Math.cos(pitch),sp=Math.sin(pitch);const x1=x*cy-z*sy,z1=x*sy+z*cy,y2=y*cp-z1*sp,z2=y*sp+z1*cp;const d=3.1/(z2+3.3),sc=Math.min(W,H)*0.42*zoom;return{sx:W*0.46+panX+x1*d*sc,sy:H*0.52+panY-y2*d*sc,d,z:z2};}
async function loadAll(){
 const [r1,r2]=await Promise.all([fetch("/api/world4d/state"),fetch("/api/drakon/tree4d")]);
 const d1=await r1.json(),d2=await r2.json();
 ents=d1.entities||[];cols=d1.colonies||[];dtree=d2.nodes||[];
 stEl.innerHTML="Узлов БД: <b>"+ents.length+"</b> | Ромашек GoKAN: <b>"+cols.length+"</b> | ДРАКОН-4D: <b>"+(d2.state||"start")+"</b>";
 renderRadar();
}
function renderRadar(){
 const top=ents.slice(0,18);
 radar.innerHTML=top.map(e=>"<div class=card onclick=\"focusNode('"+e.doc_id+"')\"><b>"+(e.title||e.doc_id)+"</b><div class=sub>"+e.zone+" • "+e.source+" • KAN #"+e.kan_node+"</div></div>").join("");
}
function focusNode(id){const f=ents.find(x=>x.doc_id===id);if(f){sel=f;panX=0;panY=0;zoom=2.4;}}
async function pulseWave(){await fetch("/api/world4d/pulse",{method:"POST"});loadAll();}
async function syncDB(){await fetch("/api/world4d/sync",{method:"POST"});loadAll();}
async function stepDrakon(){const r=await fetch("/api/drakon/fire",{method:"POST",body:JSON.stringify({guard:"shop_done"})});const d=await r.json();if(d.blocked){await fetch("/api/drakon/fire",{method:"POST",body:JSON.stringify({guard:"gokan_synced"})});}loadAll();}
async function buildCad4D(openGui){
 const nodes=[{id:"n1",kind:"start",label:"Основание",radius:cadRadius,height:6,active:true},{id:"n2",kind:"question",label:"Ствол ДРАКОН",radius:cadRadius*0.65,height:cadHeight,active:true},{id:"n3",kind:"end",label:"Венец GoKAN",radius:cadRadius*0.85,height:7,active:true}];
 const r=await fetch("/api/drakon_cad/build",{method:"POST",body:JSON.stringify({title:"Изделие_4D",nodes,open_gui:openGui})});
 const d=await r.json();stEl.innerHTML="<b>"+d.summary+"</b>";loadAll();
}
function drawCadWireframe(){
 const r=(cadRadius/45)*0.22,h=(cadHeight/30)*0.26,y0=0.46;
 const pts=[];for(let i=0;i<12;i++){const a=i*Math.PI/6;pts.push([Math.cos(a)*r,y0,Math.sin(a)*r]);pts.push([Math.cos(a)*r*0.75,y0+h,Math.sin(a)*r*0.75]);}
 ctx.strokeStyle="#38bdf8";ctx.lineWidth=1.5;
 for(let i=0;i<12;i++){const b1=proj(...pts[i*2]),t1=proj(...pts[i*2+1]),b2=proj(...pts[((i+1)%12)*2]),t2=proj(...pts[((i+1)%12)*2+1]);ctx.beginPath();ctx.moveTo(b1.sx,b1.sy);ctx.lineTo(t1.sx,t1.sy);ctx.lineTo(t2.sx,t2.sy);ctx.moveTo(b1.sx,b1.sy);ctx.lineTo(b2.sx,b2.sy);ctx.stroke();}
}
function loop(){
 if(spin&&!drag)yaw+=0.0022;
 ctx.clearRect(0,0,W,H);
 ctx.strokeStyle="rgba(148,163,184,0.28)";ctx.lineWidth=1;
 for(let i=-4;i<=4;i++){const a=proj(i*0.25,-0.55,-1),b=proj(i*0.25,-0.55,1),c=proj(-1,-0.55,i*0.25),d=proj(1,-0.55,i*0.25);ctx.beginPath();ctx.moveTo(a.sx,a.sy);ctx.lineTo(b.sx,b.sy);ctx.moveTo(c.sx,c.sy);ctx.lineTo(d.sx,d.sy);ctx.stroke();}
 for(let i=0;i<ents.length;i++){
  const e=ents[i],p=proj(e.pos.x,e.pos.y,e.pos.z);if(p.z<-2.5)continue;
  const isSel=sel&&sel.doc_id===e.doc_id;
  ctx.fillStyle=isSel?"#facc15":(e.zone==="ядро"?"#38bdf8":(e.zone==="орбита"?"#818cf8":"#475569"));
  ctx.beginPath();ctx.arc(p.sx,p.sy,Math.max(1.8,(isSel?7:3.2)*p.d),0,6.28);ctx.fill();
  if((zoom>1.6||isSel)&&i<90){ctx.fillStyle="#334155";ctx.font="11px system-ui";ctx.fillText((e.title||"").slice(0,28),p.sx+6,p.sy+3);}
 }
 for(let i=0;i<cols.length;i++){
  const c=cols[i],p=proj(c.x,c.y,c.z);
  ctx.strokeStyle="rgba(250,204,21,0.55)";ctx.beginPath();ctx.arc(p.sx,p.sy,Math.max(4,7*p.d),0,6.28);ctx.stroke();
 }
 let prevP=null;
 for(let i=0;i<dtree.length;i++){
  const n=dtree[i];if(n.t>timeT)continue;
  const p=proj(n.x,n.y,n.z);
  if(n.kind==="main"&&prevP){ctx.strokeStyle="#22c55e";ctx.lineWidth=2.6;ctx.beginPath();ctx.moveTo(prevP.sx,prevP.sy);ctx.lineTo(p.sx,p.sy);ctx.stroke();}
  if(n.kind==="alt"&&prevP){ctx.strokeStyle="#f59e0b";ctx.lineWidth=1.4;ctx.beginPath();ctx.moveTo(prevP.sx,prevP.sy);ctx.lineTo(p.sx,p.sy);ctx.stroke();}
  if(n.kind==="main")prevP=p;
  ctx.fillStyle=n.active?"#22c55e":(n.kind==="alt"?"#f59e0b":"#94a3b8");
  ctx.beginPath();ctx.arc(p.sx,p.sy,n.active?7:4.5,0,6.28);ctx.fill();
  ctx.fillStyle="#0f172a";ctx.font="bold 11.5px system-ui";ctx.fillText(n.title.slice(0,32),p.sx+9,p.sy+4);
 }
 drawCadWireframe();
 if(fieldMode){ drawInfiniteField(); } else { drawIdealShapes(); drawHnswEdges(); }
 requestAnimationFrame(loop);
}

let shapeFloats = new Float32Array(0);
async function shAct(payload){
  await fetch('/api/world4d/shapes/action',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
}
async function pollShapesBin(){
  try{
    const r = await fetch('/api/world4d/shapes.bin');
    shapeFloats = new Float32Array(await r.arrayBuffer());
  }catch(e){}
  setTimeout(pollShapesBin, 90);
}
async function pollShapesMeta(){
  try{
    const r = await fetch('/api/world4d/shapes/state');
    const st = await r.json();
    const el = document.getElementById('sh_stat');
    if(el){
      if(fieldMode) return;
      if(!st.enabled){ el.textContent = 'Слой выключен'; }
      else if(st.melt_count === 0 && st.ura_count > 0){
        el.style.color = '#059669';
        el.textContent = '🎉 УРА — СОВМЕЩЕНИЕ! Все (' + st.ura_count + ') в эталоне';
      } else {
        el.style.color = '#b45309';
        el.textContent = '✨ Эталонов: ' + st.ura_count + ' | 🔥 Плавится: ' + st.melt_count;
      }
    }
    const lst = document.getElementById('sh_list');
    if(st && st.nodes) lastShapeNodes = st.nodes;
    if(lst && st.nodes){
      lst.innerHTML = st.nodes.map(n => {
        const c = drakonCanonMap[n.id];
        const info = c ? ('<div id="dc_' + n.id + '" style="display:none;margin-top:5px;padding:6px;background:#f8fafc;border-left:3px solid ' + (n.ura?'#059669':'#d97706') + ';font-size:11px;line-height:1.35">' +
          '<div><b>📍 Где лежит:</b> ' + c.where + '</div>' +
          '<div><b>🔧 Как собирать:</b> ' + c.how + '</div>' +
          '<div><b>💡 Почему так:</b> ' + c.why + '</div>' +
          '<div style="color:' + (n.ura?'#059669':'#b45309') + ';margin-top:3px"><b>ДРАКОН:</b> ' + (n.ura?'Шампур: Путь открыт (УРА)':'Отвод вправо: Стоп, доработка!') + '</div>' + '<button style="margin-top:5px;padding:4px 8px;background:#0284c7;font-size:11px" onclick="event.stopPropagation();buildBomCad(\'' + n.id + '\')">📐 Выточить 3D-деталь (.STL / .SCAD)</button><div id="cad_res_' + n.id + '" style="font-size:10.5px;color:#0369a1;margin-top:3px"></div></div>') : '';
        return '<div class="it" onclick="toggleShapeCard(\'' + n.id + '\')"><b>' + n.title + '</b> — ' +
          (n.ura ? '<span style="color:#059669;font-weight:700">УРА (Δ=' + n.max_delta + ')</span>' : '<span style="color:#d97706;font-weight:700">Плавится (Δ=' + n.max_delta + ')</span>') +
          '<div style="color:#64748b;font-size:11px">' + n.ns + ' • ' + n.archetype + (c?' (клик — паспорт ДРАКОН)':'') + '</div>' + info + '</div>';
      }).join('');
    }
  }catch(e){}
  setTimeout(pollShapesMeta, 650);
}
function drawIdealShapes(){
  const nVerts = shapeFloats.length / 11;
  for(let g=0; g<nVerts; g+=4){
    const idealPts = [], realPts = [];
    let grpUra = true;
    for(let s=0; s<4 && g+s<nVerts; s++){
      const o = (g+s)*11;
      const rx=shapeFloats[o+1], ry=shapeFloats[o+2], rz=shapeFloats[o+3];
      const ix=shapeFloats[o+4], iy=shapeFloats[o+5], iz=shapeFloats[o+6];
      const tx=shapeFloats[o+7], ty=shapeFloats[o+8], tz=shapeFloats[o+9];
      const delta=shapeFloats[o+10];
      if(delta >= 0.015) grpUra = false;
      const pI = proj(ix,iy,iz), pR = proj(rx,ry,rz), pT = proj(tx,ty,tz);
      idealPts.push(pI); realPts.push(pR);
      ctx.strokeStyle = 'rgba(56,189,248,0.45)'; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(pT.sx,pT.sy); ctx.lineTo(pR.sx,pR.sy); ctx.stroke();
      ctx.fillStyle = 'rgba(148,163,184,0.65)';
      ctx.beginPath(); ctx.arc(pI.sx,pI.sy,3.2,0,6.28); ctx.fill();
      ctx.fillStyle = delta < 0.015 ? '#10b981' : '#f59e0b';
      ctx.beginPath(); ctx.arc(pR.sx,pR.sy,delta < 0.015 ? 6 : 5,0,6.28); ctx.fill();
    }
    ctx.strokeStyle = 'rgba(148,163,184,0.42)'; ctx.setLineDash(Array(0)); ctx.lineWidth = 1.2;
    for(let a=0;a<idealPts.length;a++) for(let b=a+1;b<idealPts.length;b++){
      ctx.beginPath(); ctx.moveTo(idealPts[a].sx,idealPts[a].sy); ctx.lineTo(idealPts[b].sx,idealPts[b].sy); ctx.stroke();
    }
    ctx.setLineDash([]);
    ctx.strokeStyle = grpUra ? '#10b981' : 'rgba(245,158,11,0.85)';
    ctx.lineWidth = grpUra ? 2.6 : 1.5;
    for(let a=0;a<realPts.length;a++) for(let b=a+1;b<realPts.length;b++){
      ctx.beginPath(); ctx.moveTo(realPts[a].sx,realPts[a].sy); ctx.lineTo(realPts[b].sx,realPts[b].sy); ctx.stroke();
    }
  }
}


let lastShapeNodes = [];
let hnswGraphData = { hnsw_edges: [], assembly_edges: [], pagerank: {} };
async function pollHnswGraph(){
  try{
    const r = await fetch('/api/world4d/hnsw-graph');
    const d = await r.json();
    if(d && d.ok) hnswGraphData = d;
  }catch(e){}
  setTimeout(pollHnswGraph, 1600);
}
function drawHnswEdges(){
  const nVerts = shapeFloats.length / 11;
  const nodeCenters = {};
  for(let g=0; g<nVerts; g+=4){
    const idx = Math.floor(g/4);
    const meta = lastShapeNodes[idx];
    if(!meta) continue;
    let cx=0, cy=0, cz=0, cnt=0, grpUra=true;
    for(let s=0; s<4 && g+s<nVerts; s++){
      const o = (g+s)*11;
      cx += shapeFloats[o+1]; cy += shapeFloats[o+2]; cz += shapeFloats[o+3]; cnt++;
      if(shapeFloats[o+10] >= 0.015) grpUra = false;
    }
    if(cnt > 0){
      const pC = proj(cx/cnt, cy/cnt, cz/cnt);
      nodeCenters[meta.id] = { sx: pC.sx, sy: pC.sy, ura: grpUra };
      const pr = (hnswGraphData.pagerank && hnswGraphData.pagerank[meta.id]) ? hnswGraphData.pagerank[meta.id] : 0;
      if(pr > 0.03){
        ctx.strokeStyle = grpUra ? 'rgba(16,185,129,0.55)' : 'rgba(245,158,11,0.55)';
        ctx.lineWidth = 1.3;
        ctx.beginPath(); ctx.arc(pC.sx, pC.sy, 10 + Math.min(8, pr * 60), 0, 6.28); ctx.stroke();
      }
    }
  }
  (hnswGraphData.hnsw_edges || []).forEach(e => {
    const a = nodeCenters[e.src], b = nodeCenters[e.dst];
    if(!a || !b) return;
    ctx.strokeStyle = 'rgba(14,165,233,0.38)';
    ctx.lineWidth = Math.min(2.4, 0.35 / (e.dist + 0.12));
    ctx.beginPath(); ctx.moveTo(a.sx, a.sy); ctx.lineTo(b.sx, b.sy); ctx.stroke();
  });
  (hnswGraphData.assembly_edges || []).forEach(e => {
    const a = nodeCenters[e.src], b = nodeCenters[e.dst];
    if(!a || !b) return;
    const ok = a.ura && b.ura;
    ctx.strokeStyle = ok ? 'rgba(16,185,129,0.82)' : 'rgba(245,158,11,0.88)';
    ctx.lineWidth = ok ? 2.5 : 2.1;
    ctx.beginPath(); ctx.moveTo(a.sx, a.sy); ctx.lineTo(b.sx, b.sy); ctx.stroke();
  });
}
pollHnswGraph();

let drakonCanonMap = {};
async function loadDrakonCanon(){
  try{
    const r = await fetch('/api/world4d/shapes/canon');
    const d = await r.json();
    (d.skewer_steps || []).forEach(st => { drakonCanonMap[st.id] = st; });
  }catch(e){}
}

async function buildBomCad(nid){
  const out = document.getElementById('cad_res_' + nid);
  if(out) out.textContent = 'Сборка 3D-сетки SDFX...';
  try{
    const r = await fetch('/api/drakon_cad/build', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({node_id: nid, open_gui: false})
    });
    const d = await r.json();
    if(out) out.textContent = d.summary || 'Готово';
  }catch(e){
    if(out) out.textContent = 'Ошибка САПР';
  }
}

function toggleShapeCard(id){
  const el = document.getElementById('dc_' + id);
  if(el) el.style.display = (el.style.display === 'none') ? 'block' : 'none';
}
loadDrakonCanon();

pollShapesBin(); pollShapesMeta();

let fieldMode = false;
let fieldCam = { cx: 0, cy: 0, cz: 0, radius: 2000, lod: 1, label: 'Макро-обзор (2 км • LOD 1)' };
let fieldNodes = [];


function switchTab(name){
  ['cam','cozo','cad','net'].forEach(k => {
    const t = document.getElementById('tb_' + k);
    const p = document.getElementById('pn_' + k);
    if(t) t.classList.toggle('act', k === name);
    if(p) p.classList.toggle('act', k === name);
  });
  if(name === 'cozo') pollShapesMeta();
}
function resetCam(){ yaw=0.55; pitch=0.28; zoom=1.1; panX=0; panY=0; }
function pulse(){
  const q = (document.getElementById('pq')||{}).value || '';
  fetch('/api/world4d/pulse',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({query:q})}).then(()=>loadAll());
}
function sync(){ syncDB(); fetch('/api/drakon/field/sync',{method:'POST'}); }
function pause(){ spin = !spin; fetch('/api/world4d/toggle_pause',{method:'POST'}); }

function toggleFieldMode(){
  fieldMode = !fieldMode;
  const btn = document.getElementById('btn_field_mode');
  if(btn) btn.textContent = fieldMode ? '🔮 Режим: Бесконечное 4D-поле (вернуть Кристалл)' : '🌌 Режим: Кристалл ↔ Бесконечное 4D-поле';
  if(fieldMode) pollDrakonField();
}

function flyFieldTo(cx, cy, cz, radius, lod, label){
  fieldMode = true;
  fieldCam = { cx: cx, cy: cy, cz: cz, radius: radius, lod: lod, label: label || ('LOD ' + lod) };
  const btn = document.getElementById('btn_field_mode');
  if(btn) btn.textContent = '🔮 Режим: Бесконечное 4D-поле (вернуть Кристалл)';
  pollDrakonField();
}

async function addFieldSchemaPrompt(){
  const title = prompt('Название новой схемы состояний в 4D-поле:', 'Новый узел сборки / контроля');
  if(!title) return;
  const explain = prompt('Понятное объяснение (что делает и как стыкуется):', 'Связанный узел в общем пространстве проекта');
  await fetch('/api/drakon/field/upsert', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
      title: title, explain: explain || '', parent_id: 'sys_polyana',
      lod: fieldCam.lod, x: fieldCam.cx + 15, y: fieldCam.cy + 5, z: fieldCam.cz - 10, ura: true
    })
  });
  pollDrakonField();
}

async function pollDrakonField(){
  if(!fieldMode){ return; }
  try{
    const url = '/api/drakon/field?cx=' + fieldCam.cx + '&cy=' + fieldCam.cy + '&cz=' + fieldCam.cz + '&radius=' + fieldCam.radius + '&lod=' + fieldCam.lod;
    const r = await fetch(url);
    const d = await r.json();
    fieldNodes = d.nodes || [];
    const el = document.getElementById('sh_stat');
    if(el){
      el.style.color = '#0284c7';
      el.textContent = '🌌 ' + fieldCam.label + ' | Схем в окне: ' + fieldNodes.length + ' из ' + (d.matched_total || fieldNodes.length);
    }
    const lst = document.getElementById('sh_list');
    if(lst){
      const navBar = '<div style="display:flex;gap:4px;margin-bottom:5px">' +
        '<button class="s" style="padding:3px 6px;font-size:10.5px" onclick="flyFieldTo(0,0,0,2000,1,\'Макро (2 км • LOD 1)\')">🌍 2 км</button>' +
        '<button class="s" style="padding:3px 6px;font-size:10.5px" onclick="flyFieldTo(420,60,-280,180,2,\'Завод Поляна (LOD 2)\')">🚜 Завод</button>' +
        '<button class="s" style="padding:3px 6px;font-size:10.5px" onclick="flyFieldTo(437,67,-282,15,3,\'Шестерня+Датчик (LOD 3)\')">⚙️ КПП 15м</button>' +
        '<button class="g" style="padding:3px 6px;font-size:10.5px" onclick="addFieldSchemaPrompt()">➕ Узел</button></div>';
      lst.innerHTML = navBar + fieldNodes.map(n => {
        const nextLod = Math.min(3, (n.lod || 0) + 1);
        const nextRad = nextLod === 1 ? 500 : (nextLod === 2 ? 90 : 18);
        return '<div class="it" onclick="flyFieldTo(' + n.x + ',' + n.y + ',' + n.z + ',' + nextRad + ',' + nextLod + ',\'' + (n.title||'').replace(/'/g,'') + ' (LOD ' + nextLod + ')\')">' +
          '<b>[LOD ' + n.lod + '] ' + n.title + '</b> — <span style="color:' + (n.ura?'#059669':'#d97706') + ';font-weight:700">' + n.state + '</span>' +
          '<div style="color:#475569;font-size:11px;margin-top:2px">' + (n.explain || '') + '</div>' +
          '<div style="color:#0284c7;font-size:10.5px;margin-top:2px">Клик — подлететь ближе (LOD ' + nextLod + ') • Коорд: (' + n.x + ', ' + n.y + ', ' + n.z + ')</div></div>';
      }).join('');
    }
  }catch(e){}
  if(fieldMode) setTimeout(pollDrakonField, 1400);
}

function drawInfiniteField(){
  const normScale = 1.0 / Math.max(12.0, fieldCam.radius * 0.45);
  const ptsMap = {};
  fieldNodes.forEach(n => {
    const nx = (n.x - fieldCam.cx) * normScale;
    const ny = (n.y - fieldCam.cy) * normScale;
    const nz = (n.z - fieldCam.cz) * normScale;
    const p = proj(nx, ny, nz);
    ptsMap[n.id] = { sx: p.sx, sy: p.sy, n: n };
  });
  fieldNodes.forEach(n => {
    const a = ptsMap[n.id];
    const b = n.parent_id ? ptsMap[n.parent_id] : null;
    if(a && b){
      ctx.strokeStyle = n.ura ? 'rgba(16,185,129,0.72)' : 'rgba(245,158,11,0.85)';
      ctx.lineWidth = 2.0;
      ctx.beginPath(); ctx.moveTo(b.sx, b.sy); ctx.lineTo(a.sx, a.sy); ctx.stroke();
    }
  });
  fieldNodes.forEach(n => {
    const p = ptsMap[n.id];
    if(!p) return;
    const r = n.lod === 0 ? 11 : (n.lod === 1 ? 8 : (n.lod === 2 ? 6 : 5));
    ctx.strokeStyle = n.ura ? 'rgba(56,189,248,0.6)' : 'rgba(245,158,11,0.8)';
    ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.arc(p.sx, p.sy, r + 4, 0, 6.28); ctx.stroke();
    ctx.fillStyle = n.ura ? '#10b981' : '#f59e0b';
    ctx.beginPath(); ctx.arc(p.sx, p.sy, r, 0, 6.28); ctx.fill();
    ctx.fillStyle = '#0f172a';
    ctx.font = 'bold 11.5px system-ui';
    ctx.fillText('[LOD ' + n.lod + '] ' + (n.title || '').slice(0, 34), p.sx + r + 7, p.sy + 4);
  });
}

(function injectFieldToggleBtn(){
  const st = document.getElementById('sh_stat');
  if(st && !document.getElementById('btn_field_mode')){
    const b = document.createElement('button');
    b.id = 'btn_field_mode';
    b.style.cssText = 'background:#0284c7;margin-bottom:6px';
    b.textContent = '🌌 Режим: Кристалл ↔ Бесконечное 4D-поле';
    b.onclick = toggleFieldMode;
    st.parentNode.insertBefore(b, st);
  }
})();

loadAll(); loop();
