package main

import (
	"encoding/json"
	"net/http"
	"os/exec"
)

const uiHTML = `<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<title>Варанаси • Пульт Go-Матрёшки v2</title>
<style>
  body { font-family: system-ui, sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 18px; }
  .wrap { max-width: 960px; margin: 0 auto; display: grid; gap: 14px; }
  .card { background: #1e293b; border: 1px solid #334155; border-radius: 12px; padding: 14px 18px; }
  .row { display: flex; gap: 10px; flex-wrap: wrap; align-items: center; justify-content: space-between; }
  button { background: #2563eb; color: #fff; border: none; border-radius: 8px; padding: 9px 14px; cursor: pointer; font-weight: 600; }
  button.warn { background: #b45309; }
  button:disabled { opacity: 0.5; cursor: wait; }
  input[type=text] { flex: 1; background: #0f172a; color: #f8fafc; border: 1px solid #475569; border-radius: 8px; padding: 10px; font-size: 15px; }
  .chat { display: flex; flex-direction: column; gap: 10px; max-height: 440px; overflow-y: auto; }
  .msg { background: #0f172a; border-left: 3px solid #38bdf8; padding: 10px 12px; border-radius: 8px; font-size: 14px; line-height: 1.45; }
  .meta { color: #94a3b8; font-size: 12px; margin-bottom: 4px; }
</style>
</head>
<body>
<div class="wrap">
  <div class="card row">
    <div>
      <h2 style="margin:0 0 4px 0;">🪆 Варанаси • Единый Пульт Go-Матрёшки v2</h2>
      <div class="meta" id="telemetry">Загрузка телеметрии ОЗУ и 40 000 KAN...</div>
    </div>
    <div class="row">
      <button style="background:#0ea5e9" onclick="window.open('http://127.0.0.1:5080','_blank')">🔭 Осмотр проекта</button><button onclick="refreshDiag()">🔄 Обновить</button>
      <button class="warn" onclick="switchMode('old')">⏪ Вернуть Старый Эталон</button>
    </div>
  </div>

  <div class="card">
    <div class="chat" id="chatBox">
      <div class="msg"><div class="meta">Система • Готово</div>Единый пульт подключён к Go-Матрёшке v2 (:8200), кольцевой арене mmap и 40 000 KAN-ромашкам. Задайте вопрос ниже.</div>
    </div>
    <div class="row" style="margin-top:12px;">
      <input type="text" id="promptInput" placeholder="Напишите сообщение для каскада Матрёшки..." onkeydown="if(event.key==='Enter') sendPulse()">
      <button onclick="sendPulse()" id="sendBtn">🚀 Отправить</button>
    </div><div class="row" style="margin-top:10px;padding-top:10px;border-top:1px solid #334155;">
<label><input type="checkbox" id="vAuto" checked> 🔊 Голос Главного Мозга</label>
<select id="vSpk"><option value="eugene">eugene (Евгений)</option><option value="aidar">aidar (Айдар)</option><option value="xenia">xenia (Ксения)</option><option value="baya">baya (Бая)</option><option value="kseniya">kseniya (Ксения-2)</option></select>
<select id="vMode"><option value="live">Живая беседа</option><option value="clear">Ясный</option><option value="thoughtful">Вдумчивый</option></select>
<button class="warn" onclick="vSpeak(document.getElementById('promptInput').value||'Проверка пяти голосов Силеро пять шесть!')">🔊 Тест</button>
<button onclick="vStop()">⏹ Стоп</button></div>
  </div>
</div>
<script>
let vC=null,vQ=[],vP=false,vA=null;
function vStop(){if(vC){vC.abort();vC=null}vQ=[];if(vA){vA.pause();vA=null}vP=false}
function vNext(){if(vP||!vQ.length)return;vP=true;vA=new Audio('data:audio/wav;base64,'+vQ.shift());vA.onended=()=>{vP=false;vNext()};vA.play().catch(()=>vP=false)}
async function vSpeak(t){if(!t)return;vStop();vC=new AbortController();const r=await fetch('/api/voice/stream',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:t,speaker:document.getElementById('vSpk').value,mode:document.getElementById('vMode').value,rate:1.0}),signal:vC.signal});const rd=r.body.getReader(),dc=new TextDecoder();let b='';while(true){const{done,value}=await rd.read();if(done)break;b+=dc.decode(value,{stream:true});const ls=b.split('\n');b=ls.pop();for(const l of ls)if(l.trim()){const o=JSON.parse(l);if(o.wav_b64){vQ.push(o.wav_b64);vNext()}}}}
document.addEventListener('keydown',e=>{if(e.key==='Escape')vStop()});
async function refreshDiag() {
  try {
    const r = await fetch('/diag');
    const d = await r.json();
    document.getElementById('telemetry').innerText =
      'Свободно ОЗУ: ' + d.sys_avail_mb + ' МБ | Swap свободно: ' + d.swap_free_mb +
      ' МБ | Воркеров в строю: ' + d.active_workers + ' | Таймаут сторожа: 45 сек';
  } catch (e) { document.getElementById('telemetry').innerText = 'Связь с /diag...'; }
}
async function sendPulse() {
  const inp = document.getElementById('promptInput');
  const txt = inp.value.trim();
  if (!txt) return;
  inp.value = '';
  const box = document.getElementById('chatBox');
  box.innerHTML += '<div class="msg" style="border-color:#22c55e"><div class="meta">Вы</div>' + txt + '</div>';
  const btn = document.getElementById('sendBtn');
  btn.disabled = true; btn.innerText = '⏳ Каскад работает...';
  try {
    const r = await fetch('/pulse', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({text: txt}) });
    const d = await r.json();
    box.innerHTML += '<div class="msg"><div class="meta">Матрёшка v2 • KAN: ' + d.kan_us + ' мкс (корзина #' + d.kan_bucket + ', слот mmap #' + d.mmap_slot + ')</div>' +
      '<b>🧭 Маршрутизатор:</b> ' + d.router_pipe + '<br>' +
      '<b>💎 Экстрактор:</b> ' + d.extract_pipe + '<br>' +
      '<b>🧠 Главный Мозг:</b> ' + d.brain_pipe + '</div>';
    box.scrollTop = box.scrollHeight; if(document.getElementById("vAuto").checked) vSpeak(d.brain_pipe);
  } catch (e) {
    box.innerHTML += '<div class="msg" style="border-color:#ef4444">Ошибка: ' + e + '</div>';
  }
  btn.disabled = false; btn.innerText = '🚀 Отправить';
  refreshDiag();
}
async function switchMode(mode) {
  if (!confirm('Переключить контур в режим: ' + mode.toUpperCase() + '?')) return;
  const r = await fetch('/switch?mode=' + mode, {method:'POST'});
  alert(await r.text());
}
refreshDiag();
setInterval(refreshDiag, 5000);
</script>
</body>
</html>`

func registerWebUI(mux *http.ServeMux) {
	mux.HandleFunc("GET /ui", func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Query().Get("embed") != "1" {
			http.Redirect(w, r, "/#ui", http.StatusFound)
			return
		}
		w.Header().Set("Content-Type", "text/html; charset=utf-8"); _, _ = w.Write([]byte(launcherHTML))
	})
	mux.HandleFunc("GET /ui/legacy", func(w http.ResponseWriter, r *http.Request) {
		http.Redirect(w, r, "/ui", http.StatusFound)
	})
	mux.HandleFunc("POST /switch", func(w http.ResponseWriter, r *http.Request) {
		mode := r.URL.Query().Get("mode")
		if mode != "old" && mode != "new" {
			mode = "status"
		}
		out, _ := exec.Command("/usr/local/bin/varanasi-switch", mode).CombinedOutput()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "output": string(out)})
	})
}
