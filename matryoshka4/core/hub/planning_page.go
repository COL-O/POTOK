package main

import (
	"net/http"
)

func registerPlanningPage(mux *http.ServeMux) {
	mux.HandleFunc("GET /ui/planning", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		_, _ = w.Write([]byte(planningHTML))
	})
}

const planningHTML = `<!doctype html><html lang="ru"><head><meta charset="utf-8"><title>Штаб Планирования — Узел Варанаси</title>
<style>
body{margin:0;font-family:system-ui,sans-serif;background:#f4f6f9;color:#1e293b}
.top{background:#fff;border-bottom:1px solid #e2e8f0;padding:12px 20px;display:flex;justify-content:space-between;align-items:center}
.wrap{display:flex;min-height:calc(100vh - 54px)}
.side{width:240px;background:#fff;border-right:1px solid #e2e8f0;padding:14px;display:flex;flex-direction:column;gap:6px}
.mi{padding:9px 12px;border-radius:7px;cursor:pointer;font-size:13px;color:#475569;font-weight:500}
.mi.act{background:#eff6ff;color:#1d4ed8;font-weight:600}
.main{flex:1;padding:18px;max-width:1180px}
.card{background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:16px;margin-bottom:14px}
.btn{background:#2563eb;color:#fff;border:0;border-radius:6px;padding:7px 13px;cursor:pointer;font-weight:600;font-size:13px}
.btn_g{background:#059669}
.rsz{resize:both;overflow:auto;border:1px solid #cbd5e1;border-radius:8px;padding:10px;background:#fff;min-height:120px}
table{width:100%;border-collapse:collapse;font-size:12px}
th,td{padding:7px;border-bottom:1px solid #e2e8f0;text-align:left;vertical-align:top}
th{background:#f1f5f9}
</style></head><body>
<div class="top"><div><b>🏛️ ШТАБ ПЛАНИРОВАНИЯ УЗЛА ВАРАНАСИ</b> <span style="color:#64748b;font-size:12px">• Сначала планирование — потом действие (от нано-уровня до больших проектов)</span></div>
<div><a href="/" style="text-decoration:none;color:#2563eb;font-weight:600;font-size:13px">← В Центр Запуска</a></div></div>
<div class="wrap"><div class="side">
<div id="t1" class="mi act" onclick="ptab(1)">📋 1. Директивы и Поток Задач</div>
<div id="t2" class="mi" onclick="ptab(2)">🧭 2. Роли и Методы Планирования</div>
<div id="t3" class="mi" onclick="ptab(3)">🏭 3. Школа СССР и Японии (Примеры)</div>
<div id="t4" class="mi" onclick="ptab(4)">📡 4. Внутренний Go-Observe</div>
</div><div class="main">

<div id="v1" class="card"><h3 style="margin-top:0">📋 Сквозной Граф Задач (Госплан + Японский Канбан)</h3>
<div id="dirBanner" style="background:#f0fdf4;border:1px solid #bbf7d0;padding:10px;border-radius:7px;font-size:13px;color:#166534;margin-bottom:10px"></div>
<div class="rsz" id="tasksBox">Загрузка графа задач...</div>
<div style="display:grid;grid-template-columns:2fr 180px 140px;gap:8px;margin-top:10px">
<input id="nTitle" placeholder="Новый шаг / задача (от нано-уровня до модуля)..." style="padding:7px;border:1px solid #cbd5e1;border-radius:6px">
<select id="nRole" style="padding:7px;border:1px solid #cbd5e1;border-radius:6px"><option value="installer">Установщик</option><option value="sysadmin">Настройщик серверов</option><option value="archivist">Архивист</option><option value="electronics">Электронщик</option></select>
<button class="btn btn_g" onclick="addStep()">➕ Добавить в план</button></div>
<input id="nKaizen" placeholder="Кайдзен-обоснование (какой ресурс экономит и с чем связано в графе)..." style="width:100%;margin-top:6px;padding:7px;border:1px solid #cbd5e1;border-radius:6px">
</div>

<div id="v2" class="card" style="display:none"><h3 style="margin-top:0">🧭 Специализации и Теоретическая База Отдела (NS: planning)</h3>
<div class="rsz" id="rolesMethodsBox">Загрузка методов...</div></div>

<div id="v3" class="card" style="display:none"><h3 style="margin-top:0">🏭 Исторические Опоры: Эвакуация заводов СССР (1941) и Японский Кайдзен</h3>
<div style="line-height:1.6;font-size:14px">
<p><b>1. Великая промышленная эвакуация СССР (1941–1942 гг.):</b> Более 1500 заводов были перемещены на тысячи километров и запущены в чистом поле за считанные недели. Станки подключались к питанию и начинали выпуск деталей ещё до возведения стен цехов. Это стало возможным благодаря <b>жёсткому сетевому графику, полной спецификации узлов и предварительной увязке всех смежников</b> до начала движения.</p>
<p><b>2. Японская производственная система (Toyota / Хосин Канри / Кайдзен):</b> 80% усилий вкладывается в проектирование потока и устранение потерь на бумаге и доске (<i>Немаваси</i>), после чего исполнение идёт как единый ритм без сбоев и переделок.</p>
<p><b>3. Наш закон в Узле Варанаси:</b> От нано-уровня (1 правка в Go или SurrealDB) до развёртывания больших подсистем — <b>сначала модель планирует шаги и проверяет квоту ОЗУ в Штабе Планирования, и только потом действует</b>.</p>
</div></div>

<div id="v4" class="card" style="display:none"><h3 style="margin-top:0">📡 Внутренний Монолитный Go-Observe (Телеметрия ядра :8200)</h3>
<div class="rsz" style="max-height:380px"><div id="obsBox" style="font-size:12px"></div></div></div>

</div></div>
<script>
function ptab(n){for(let i=1;i<=4;i++){document.getElementById('v'+i).style.display=(i===n?'block':'none');document.getElementById('t'+i).classList.toggle('act',i===n)}}
async function loadAll(){
  const p=await(await fetch('/api/plan/board')).json();const blk=p.raw||[];
  const dirs=(blk.length>1&&blk.at(1).result)?blk.at(1).result:[];
  const tsk=(blk.length>2&&blk.at(2).result)?blk.at(2).result:[];
  if(dirs.length>0)document.getElementById('dirBanner').innerHTML='<b>'+dirs.at(0).title+'</b> • Метод: '+dirs.at(0).method+' • Квота ОЗУ: '+dirs.at(0).ram_quota_mb+' МБ';
  let h='<table><tr><th>№ / Задача</th><th>Роль-исполнитель</th><th>Этап</th><th>Кайдзен-эффект</th></tr>';
  for(const t of tsk)h+='<tr><td><b>'+t.title+'</b></td><td>'+t.role_code+'</td><td>'+t.stage+'</td><td style="color:#059669">'+(t.kaizen_note||'')+'</td></tr>';
  document.getElementById('tasksBox').innerHTML=h+'</table>';

  const o=await(await fetch('/api/observe/live')).json();const oblk=o.planning_db||[];
  const rls=(oblk.length>2&&oblk.at(2).result)?oblk.at(2).result:[];
  const mth=(oblk.length>3&&oblk.at(3).result)?oblk.at(3).result:[];
  let rm='<h4>Роли Отдела Планирования:</h4><table><tr><th>Роль</th><th>Школа</th><th>Методы и Практика</th></tr>';
  for(const r of rls)rm+='<tr><td><b>'+r.title+'</b></td><td>'+r.school+'</td><td>'+r.methods+'<div style="color:#059669">'+r.practices+'</div></td></tr>';
  rm+='</table><h4 style="margin-top:12px">Теории и Примеры SurrealQL:</h4><table><tr><th>Метод</th><th>Теория</th><th>Пример запроса</th></tr>';
  for(const m of mth)rm+='<tr><td><b>'+m.name+'</b></td><td>'+m.theory+'</td><td style="font-family:monospace;color:#1d4ed8">'+m.example_query+'</td></tr>';
  document.getElementById('rolesMethodsBox').innerHTML=rm+'</table>';
  let oh='<div style="margin-bottom:6px;color:#059669"><b>Свободно ОЗУ узла: '+o.free_ram_mb+' МБ</b> • Активных событий в кольце: '+(o.events||[]).length+'</div><table><tr><th>Время</th><th>Поток</th><th>Trace ID</th><th>Событие</th><th>Длит. (мс)</th></tr>';
for(const ev of (o.events||[]).slice().reverse()){oh+='<tr><td>'+ev.Time+'</td><td><b>'+ev.Stream+'</b></td><td style="font-family:monospace;color:#64748b">'+ev.TraceID+'</td><td>'+ev.Message+'</td><td>'+(ev.Metric||0)+'</td></tr>'}
document.getElementById('obsBox').innerHTML=oh+'</table>';
}
async function addStep(){
  const title=document.getElementById('nTitle').value.trim();if(!title)return;
  await fetch('/api/plan/add',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({title,role_code:document.getElementById('nRole').value,kaizen_note:document.getElementById('nKaizen').value})});
  document.getElementById('nTitle').value='';document.getElementById('nKaizen').value='';loadAll();
}
loadAll();setInterval(loadAll,6000);
</script></body></html>`
