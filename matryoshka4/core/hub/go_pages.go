package main

// go_pages.go — интерфейсы страниц на чистом Go.
// Заменяют python-бридж ui_bridge (council_chat.html, hq_panel.html, live_voice.js).
// Всё общается только с Go-API самой Матрёшки (:8200 / :8200).

import (
	"net/http"
)

const pageHead = `<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Варанаси • Матрёшка v3</title>
<style>
 :root{--bg:#f8fafc;--card:#ffffff;--line:#e2e8f0;--txt:#1e293b;--dim:#64748b;--acc:#38bdf8;--ok:#22c55e;--warn:#f59e0b}
 *{box-sizing:border-box}
 body{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--txt)}
 header{display:flex;gap:14px;align-items:center;padding:10px 16px;background:#ffffff;border-bottom:1px solid var(--line);flex-wrap:wrap}
 header b{font-size:16px;color:#0f172a}
 nav{display:flex;gap:6px;flex-wrap:wrap}
 nav a{color:var(--dim);text-decoration:none;padding:6px 11px;border-radius:8px;font-size:14px}
 nav a:hover{background:#f1f5f9;color:var(--txt)}
 nav a.on{background:#eef2ff;color:#4f46e5}
 main{max-width:1080px;margin:0 auto;padding:16px;display:grid;gap:14px}
 .card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px}
 h2,h3{margin:0 0 10px}
 .row{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
 input,select,textarea{background:#f8fafc;color:var(--txt);border:1px solid #cbd5e1;border-radius:8px;padding:9px 11px;font-size:14px;font-family:inherit}
 input[type=text],textarea{flex:1;min-width:220px}
 textarea{min-height:64px;resize:vertical}
 button{background:#6366f1;color:#fff;border:0;border-radius:8px;padding:9px 14px;font-weight:600;cursor:pointer}
 button.sec{background:#334155}
 button.warn{background:#b45309}
 button:disabled{opacity:.55;cursor:wait}
 .msg{background:#f8fafc;border-left:3px solid var(--acc);border-radius:8px;padding:10px 12px;margin:8px 0;font-size:14px;line-height:1.5;white-space:pre-wrap}
 .msg.me{border-color:var(--ok)}
 .msg .meta{color:var(--dim);font-size:12px;margin-bottom:4px;white-space:normal}
 .chat{max-height:52vh;overflow:auto}
 .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px}
 .k{color:var(--dim);font-size:12px}
 .v{font-size:15px;font-weight:600}
 pre{background:#f8fafc;border:1px solid var(--line);border-radius:8px;padding:10px;overflow:auto;font-size:12px;max-height:40vh}
 .bad{color:#f87171}.good{color:#4ade80}
 table{width:100%;border-collapse:collapse;font-size:13px}
 td,th{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
</style></head><body>
<header><b>🪆 Матрёшка v3</b><nav id="nav"></nav><span class="k" id="clock"></span></header>
<main>`

const pageTail = `</main>
<script>
const NAV=[["/","Главная"],["/ui/chat","Чат"],["/ui/roles","Роли"],["/ui/board","Доска"],["/ui/planning","План"],["/ui/diag","Диагностика"],["/ui/settings","Настройки"]];
document.getElementById('nav').innerHTML=NAV.map(([h,t])=>'<a href="'+h+'" class="'+(location.pathname===h?'on':'')+'">'+t+'</a>').join('');
setInterval(()=>{document.getElementById('clock').textContent=new Date().toLocaleTimeString('ru-RU')},1000);
async function j(u,o){const r=await fetch(u,o);const t=await r.text();try{return JSON.parse(t)}catch(e){return t}}
function esc(s){return String(s==null?'':s).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]))}
</script></body></html>`

const chatBody = `<div class="card">
 <h2>Живой диалог</h2>
 <div class="row" style="margin-bottom:10px">
  <select id="spk"><option>Архитектор</option><option>Летописец</option><option>Искатель</option><option>Поток</option></select>
  <select id="mode"><option value="dialog">Диалог 0.25/1.05/90</option><option value="search">Поиск 0.05/1.00/80</option><option value="synth">Синтез 0.10/1.05/120</option></select>
  <label class="k"><input type="checkbox" id="voice" checked> озвучивать</label>
  <select id="vspk"><option value="eugene">eugene</option><option value="aidar">aidar</option><option value="baya">baya</option><option value="kseniya">kseniya</option><option value="xenia">xenia</option></select>
 </div>
 <div class="chat" id="chat"></div>
 <div class="row" style="margin-top:10px">
  <input type="text" id="q" placeholder="Вопрос к Матрёшке..." onkeydown="if(event.key==='Enter')ask()">
  <button id="btn" onclick="ask()">Отправить</button>
  <button class="sec" onclick="stopVoice()">Стоп</button>
 </div>
</div>
<div class="card"><h3>Опора из базы</h3><div id="card" class="k">—</div></div>`

const chatJS = `
let vQ=[],vP=false,vA=null;
function stopVoice(){vQ=[];if(vA){vA.pause();vA=null}vP=false}
function vNext(){if(vP||!vQ.length)return;vP=true;vA=new Audio('data:audio/wav;base64,'+vQ.shift());vA.onended=()=>{vP=false;vNext()};vA.play().catch(()=>vP=false)}
async function speak(t){
 if(!document.getElementById('voice').checked||!t)return;stopVoice();
 const r=await fetch('/api/voice/stream',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:t,speaker:document.getElementById('vspk').value,mode:'live',rate:1})});
 const rd=r.body.getReader(),dc=new TextDecoder();let b='';
 while(true){const {done,value}=await rd.read();if(done)break;b+=dc.decode(value,{stream:true});const ls=b.split('\\n');b=ls.pop();
  for(const l of ls)if(l.trim()){try{const o=JSON.parse(l);if(o.wav_b64){vQ.push(o.wav_b64);vNext()}}catch(e){}}}
}
async function ask(){
 const q=document.getElementById('q').value.trim();if(!q)return;
 const box=document.getElementById('chat'),btn=document.getElementById('btn');
 document.getElementById('q').value='';btn.disabled=true;btn.textContent='Думает...';
 box.innerHTML+='<div class="msg me"><div class="meta">Вы</div>'+esc(q)+'</div>';box.scrollTop=box.scrollHeight;
 try{
  const d=await j('/api/space/ask',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode:document.getElementById('mode').value,speaker:document.getElementById('spk').value,prompt:q})});
  const rep=(d&&d.reply)||'(пусто)';
  box.innerHTML+='<div class="msg"><div class="meta">'+esc(document.getElementById('spk').value)+' • '+esc(d.mode||'')+' • '+esc(d.latency_ms||'')+' мс</div>'+esc(rep)+'</div>';
  document.getElementById('card').textContent=(d&&d.card)||'—';
  box.scrollTop=box.scrollHeight;speak(rep);
 }catch(e){box.innerHTML+='<div class="msg bad">Ошибка: '+esc(e)+'</div>'}
 btn.disabled=false;btn.textContent='Отправить';
}`

const rolesBody = `<div class="card"><h2>Роли пространства</h2><div id="active" class="grid"></div></div>
<div class="card"><h3>Создать роль</h3>
 <div class="row"><input type="text" id="c_code" placeholder="code (латиницей)"><input type="text" id="c_title" placeholder="Название"></div>
 <div class="row" style="margin-top:8px"><select id="c_mode"><option value="dialog">dialog</option><option value="search">search</option><option value="synth">synth</option></select>
 <input type="text" id="c_desc" placeholder="Описание"><input type="text" id="c_skills" placeholder="Навыки"></div>
 <div class="row" style="margin-top:8px"><button onclick="createRole()">Создать</button></div>
</div>
<div class="card"><h3>Все специальности</h3><div id="specs"></div></div>`

const rolesJS = `
async function loadRoles(){
 const d=await j('/api/roles/state');
 const act=(d&&d.active)||{},specs=(d&&d.specs)||{};
 document.getElementById('active').innerHTML=Object.keys(act).map(k=>'<div class="card"><div class="k">'+esc(k)+'</div><div class="v">'+esc((specs[act[k]]||{}).title||act[k])+'</div><div class="k">'+esc((specs[act[k]]||{}).mode||'')+'</div></div>').join('');
 let h='<table><tr><th>Код</th><th>Название</th><th>Режим</th><th>Описание</th><th></th></tr>';
 for(const c of Object.keys(specs)){const s=specs[c];
  h+='<tr><td>'+esc(c)+'</td><td>'+esc(s.title)+'</td><td>'+esc(s.mode)+'</td><td>'+esc(s.desc)+'</td><td><button class="sec" onclick="pick(&quot;'+esc(c)+'&quot;)">Назначить</button></td></tr>'}
 document.getElementById('specs').innerHTML=h+'</table>';
}
async function pick(code){
 const spk=prompt('Кому назначить роль (Архитектор/Летописец/Искатель/Поток):','Архитектор');
 if(!spk)return;await j('/api/roles/switch',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({speaker:spk,role:code})});loadRoles();
}
async function createRole(){
 const b={code:document.getElementById('c_code').value.trim(),title:document.getElementById('c_title').value.trim(),mode:document.getElementById('c_mode').value,desc:document.getElementById('c_desc').value,skills:document.getElementById('c_skills').value};
 if(!b.code||!b.title){alert('Нужны код и название');return}
 const d=await j('/api/roles/create',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)});
 alert(d&&d.ok?'Роль создана':'Ошибка: '+JSON.stringify(d));loadRoles();
}
loadRoles();`

const boardBody = `<div class="card"><h2>Цифровая доска</h2><div id="board"></div></div>
<div class="card"><h3>Режимы и напоминание среды</h3><div id="table"></div></div>
<div class="card"><h3>40 000 KAN • 4D-сфера</h3><div id="kan" class="grid"></div></div>`

const boardJS = `
async function loadBoard(){
 const b=await j('/api/space/board');
 document.getElementById('board').innerHTML='<div class="k">Концепты: '+esc((b.key_concepts||[]).join(', '))+'</div>'+
  ((b.history||[]).slice(-10).reverse().map(m=>'<div class="msg"><div class="meta">'+esc(m.speaker||m.SpeakerID||'')+' • '+esc(m.ts||m.Timestamp||'')+'</div>'+esc(m.text||m.RawText||'')+'</div>').join('')||'<div class="k">Пока пусто</div>');
 const t=await j('/api/space/table');
 const p=(t&&t.presets)||{};
 document.getElementById('table').innerHTML='<table><tr><th>Режим</th><th>temp</th><th>rep</th><th>tok</th></tr>'+
  Object.keys(p).map(k=>'<tr><td>'+esc(k)+'</td><td>'+esc(p[k].temperature)+'</td><td>'+esc(p[k].rep_penalty)+'</td><td>'+esc(p[k].max_tokens)+'</td></tr>').join('')+'</table><div class="k" style="margin-top:8px">'+esc((t&&t.env_reminder)||'')+'</div>';
 const k=await j('/api/kan/4d_sphere');
 document.getElementById('kan').innerHTML='<div class="card"><div class="k">4D-координата</div><div class="v">'+esc(JSON.stringify(k).slice(0,180))+'</div></div>';
}
loadBoard();setInterval(loadBoard,8000);`

const diagBody = `<div class="card"><h2>Диагностика узла</h2><div id="top" class="grid"></div></div>
<div class="card"><h3>Нативная база</h3><div id="db"></div></div>
<div class="card"><h3>Толмачи смыслов</h3><div id="tol"></div></div>
<div class="card"><h3>Санитар и память</h3><div id="san"></div></div>
<div class="card"><h3>Сырой ответ /diag</h3><pre id="raw"></pre></div>`

const diagJS = `
function cell(k,v,cls){return '<div class="card"><div class="k">'+esc(k)+'</div><div class="v '+(cls||'')+'">'+esc(v)+'</div></div>'}
async function loadDiag(){
 const h=await j('/health'),d=await j('/diag'),s=await j('/api/nativedb/stats'),t=await j('/api/tolmach/status'),n=await j('/api/sanitar/status'),m=await j('/api/memory/thermo');
 document.getElementById('top').innerHTML=
  cell('Служба',(h&&h.ok)?'работает':'нет',(h&&h.ok)?'good':'bad')+
  cell('Дети',h&&h.children?Object.keys(h.children).join(', '):'—')+
  cell('Свободно ОЗУ, МБ',d&&d.sys_avail_mb)+cell('Swap свободно, МБ',d&&d.swap_free_mb)+
  cell('Температура памяти',m&&(m.temp||m.temperature||JSON.stringify(m).slice(0,40)));
 document.getElementById('db').innerHTML='<pre>'+esc(JSON.stringify(s,null,1).slice(0,900))+'</pre>';
 document.getElementById('tol').innerHTML='<pre>'+esc(JSON.stringify(t,null,1).slice(0,700))+'</pre>';
 document.getElementById('san').innerHTML='<pre>'+esc(JSON.stringify(n,null,1).slice(0,700))+'</pre>';
 document.getElementById('raw').textContent=JSON.stringify(d,null,1);
}
loadDiag();setInterval(loadDiag,10000);`

func registerGoPages(mux *http.ServeMux) {
	registerSettingsPage(mux)
	page := func(body, js string) string { return pageHead + body + pageTail + "<script>" + js + "</script>" }
	mux.HandleFunc("GET /ui/chat", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		_, _ = w.Write([]byte(page(chatBody, chatJS)))
	})
	mux.HandleFunc("GET /ui/roles", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		_, _ = w.Write([]byte(page(rolesBody, rolesJS)))
	})
	mux.HandleFunc("GET /ui/board", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		_, _ = w.Write([]byte(page(boardBody, boardJS)))
	})
	mux.HandleFunc("GET /ui/diag", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		_, _ = w.Write([]byte(page(diagBody, diagJS)))
	})
}
