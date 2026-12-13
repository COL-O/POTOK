package main

import (
	"encoding/json"
	"net/http"
	"os"
	"os/exec"
	"strings"
)

func registerLauncher(mux *http.ServeMux) {
	mux.HandleFunc("GET /launcher", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		_, _ = w.Write([]byte(launcherHTML))
	})
	mux.HandleFunc("POST /api/launcher/action", func(w http.ResponseWriter, r *http.Request) {
		var req struct {
			Mode string `json:"mode"`
		}
		_ = json.NewDecoder(r.Body).Decode(&req)
		var out string
		switch req.Mode {
		case "normal_new":
			_ = os.WriteFile("/tmp/matryoshka_hold", []byte("1"), 0644)
			b, _ := exec.Command("/usr/local/bin/varanasi-switch", "new").CombinedOutput()
			out = "Обычный запуск Матрёшки-2 (соседи не тронуты): " + strings.TrimSpace(string(b))
		case "clean_full":
			_ = os.Remove("/tmp/matryoshka_hold")
			for _, p := range []int{8101, 1237, 8711} {
				_ = freeOwnPort(p)
			}
			b, _ := exec.Command("/usr/local/bin/varanasi-switch", "new").CombinedOutput()
			out = "ОЗУ очищена, полный запуск Матрёшки-2 выполнен: " + strings.TrimSpace(string(b))
		case "old_system":
			_ = os.WriteFile("/tmp/matryoshka_hold", []byte("1"), 0644)
			b, _ := exec.Command("/usr/local/bin/varanasi-switch", "old").CombinedOutput()
			out = "Запущена Старая система (Эталон): " + strings.TrimSpace(string(b))
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "message": out, "free_mb": getFreeMemMB()})
	})
}

const launcherHTML = `<!doctype html><html lang="ru"><head><meta charset="utf-8"><title>Пульт Управления и Настройки — Матрёшка 4.0 (1 + 10)</title>
<style>*{box-sizing:border-box}body{font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,sans-serif;background:#f8fafc;color:#1e293b;margin:0;height:100vh;display:flex;overflow:hidden}.sb{width:240px;background:#f8f9fc;border-right:1px solid #e2e8f0;padding:14px 10px;display:flex;flex-direction:column;gap:4px;flex-shrink:0}.sb_t{font-size:14px;font-weight:700;color:#0f172a;padding:4px 10px 10px}.grp{font-size:11px;font-weight:600;color:#94a3b8;padding:8px 10px 2px}.mi{padding:9px 10px;border-radius:7px;font-size:13px;color:#475569;cursor:pointer;font-weight:500}.mi:hover,.mi.act{background:#eef2ff;color:#4f46e5;font-weight:600}.main{flex:1;display:flex;flex-direction:column;background:#fff}.top{padding:12px 20px;border-bottom:1px solid #e2e8f0;display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap}.work{flex:1;padding:18px;background:#f8fafc;overflow-y:auto}.card{background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:16px;margin-bottom:12px;max-width:860px}.pill{padding:4px 10px;border-radius:12px;font-size:12px;font-weight:600;background:#ecfdf5;color:#059669;border:1px solid #a7f3d0}.btn{background:#6366f1;color:#fff;border:0;border-radius:7px;padding:8px 14px;font-size:13px;font-weight:600;cursor:pointer;text-decoration:none;display:inline-block}.btn_g{background:#10b981}.btn_w{background:#f59e0b}.btn_o2{background:#0ea5e9}.btn_s{background:#f1f5f9;color:#334155;border:1px solid #cbd5e1}</style></head><body>
<aside class="sb"><div id="m0" class="mi act" onclick="tab(0)" style="font-weight:700;font-size:14px;margin-bottom:4px">🚀 Запуск и Обход</div><div class="grp">РЕЖИМЫ СТАРТА УЗЛА</div>
<div id="m1" class="mi" onclick="tab(1)">🧩 Пульт 10 Отделов (1 + 10)</div>
<div id="m2" class="mi" onclick="tab(2)">😴 Тихий Покой и ОЗУ</div>
<div id="m3" class="mi" onclick="tab(3)">🔭 Ergo Observer (/obs/)</div>
<div class="grp">ДИАГНОСТИКА И ПАМЯТЬ</div>
<div id="m4" class="mi" onclick="tab(4)">📊 Осмотр ОЗУ и Соседи</div>
<div id="m5" class="mi" onclick="tab(5)">📋 Таблица и Цифровая Доска</div>
<div id="m6" class="mi" onclick="tab(6)">🎭 Свобода и Смена Ролей</div>
<div id="m7" class="mi" onclick="tab(7)">🎙️ Озвучка 4D и Слух</div><div class="grp">УПРАВЛЕНИЕ ПРОЕКТОМ</div><div id="m8" class="mi" onclick="tab(8)">⚙️ Настройки (configs/*.json)</div>
<div style="margin-top:auto;padding-top:10px;border-top:1px solid #e2e8f0;display:grid;gap:6px">
<a href="/ui/planning" target="_blank" style="background:#059669;color:#fff;text-decoration:none;padding:9px 12px;border-radius:7px;font-size:13px;font-weight:600;text-align:center;display:block;margin-bottom:6px">🏛️ Штаб Планирования ↗</a><a href="http://127.0.0.1:5080" target="_blank" class="btn btn_o2" style="text-align:center">🔭 Осмотр проекта (OpenObserve)</a>
<a href="http://127.0.0.1:5080" target="_blank" class="btn" style="text-align:center">💬 Пульт Соратников ↗</a></div></aside>
<div class="main"><div class="top"><div><b style="font-size:16px">Матрёшка 4.0 (1 + 10 на Ergo Framework) • Центр Управления</b><div style="font-size:12px;color:#64748b">Единый Оркестрант (:8200), 10 отделов (:8201..:8210), CozoDB 4D, сеть узлов и предохранитель ОЗУ</div></div><div style="display:flex;gap:8px;align-items:center"><span id="ramP" class="pill">ОЗУ: ...</span><a href="http://127.0.0.1:5080" target="_blank" class="btn btn_o2">🔭 Осмотр проекта</a><a href="/ui/settings" target="_blank" class="btn" style="background:#4f46e5">⚙️ Настройки ↗</a><button class="btn btn_s" onclick="upd()">↻ Обновить</button></div></div>
<div class="work"><div id="p0" class="card"><div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:12px"><h3 style="margin:0">🚀 Запуск, Прогрев и Общий Обход Системы</h3><span id="wmState" class="pill">Опрос прогрева...</span></div><p style="font-size:13px;color:#475569;margin-top:0">Поэтапное пробуждение и проверка всех 5 контуров перед работой: Нативная Go-БД (3 слоя памяти), 40 000 узлов GoKAN, два ONNX-Толмача, основная модель LFM2.5 (:18301) и голос Silero (:8701).</p><div id="wmOrgans" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px;margin-bottom:14px"></div><div style="display:flex;gap:8px;flex-wrap:wrap"><button class="btn btn_g" onclick="runWarmup()">🚀 Запустить прогрев и общий обход</button><button class="btn btn_s" onclick="loadWarmup()">↻ Опросить органы</button><button class="btn" onclick="tab(8)">⚙️ Открыть настройки (configs/*.json)</button></div></div><div id="p1" class="card" style="display:none"><h3 style="margin-top:0">🧩 Пульт 10 Отделов Матрёшки v3 (1 активная модель в одно время)</h3><div style="margin-bottom:8px"><button class="btn btn_s" onclick="loadDeptsV3()">↻ Обновить</button> <button class="btn btn_w" onclick="sleepAllV3()">😴 Усыпить все отделы</button></div><div id="deptsGrid">Загрузка...</div></div>
<div id="p2" class="card" style="display:none"><h3 style="margin-top:0">😴 Тихий Покой и Освобождение ОЗУ</h3><p style="font-size:13px;color:#475569">Останавливает все активные коконы и слоты моделей (:18301..:18310), переводя узел в покой (0% CPU).</p><button class="btn btn_g" onclick="sleepAllV3()">😴 Перевести все 10 отделов в Тихий Покой</button></div>
<div id="p3" class="card" style="display:none"><h3 style="margin-top:0">🔭 Живой Инспектор Ergo Observer (:9911)</h3><p style="font-size:13px;color:#475569">Прямой мониторинг узла <code>matryoshka_v3_otp@localhost</code> и акторов 10 отделов.</p><a href="/obs/" target="_blank" class="btn">🔭 Открыть Ergo Observer ↗</a> <a href="/" target="_blank" class="btn btn_g">🏠 Главный Пульт (:8200) ↗</a></div>
<div id="p4" class="card" style="display:none"><h3 style="margin-top:0">📊 Осмотр ОЗУ, Санитар и Соседи</h3><div style="margin-bottom:12px;padding:12px;background:#f8fafc;border:1px solid #cbd5e1;border-radius:8px"><div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:8px"><b style="font-size:13px;color:#0f172a">⚡ Ограничение пиков и нагрузки CPU для основной модели (по умолчанию 80%)</b><span id="cpuBadge" style="font-size:11px;background:#eef2ff;color:#4f46e5;padding:3px 9px;border-radius:10px;font-weight:600">80% от системы</span></div><div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap"><select id="cpuPct" style="padding:7px 10px;border-radius:7px;border:1px solid #cbd5e1;font-size:13px;font-weight:600"><option value="50">50% — Тихий режим (2 ядра, минимум нагрева)</option><option value="70">70% — Щадящий режим (3 ядра, запас для UI)</option><option value="80" selected>80% — Сбалансированный (по умолчанию, 3 ядра)</option><option value="90">90% — Усиленный режим (почти полная мощность)</option><option value="100">100% — Максимальный турбо (все 4 ядра, пик)</option></select><button class="btn" onclick="saveCPU()">✔ Применить лимит CPU</button><span id="cpuMsg" style="font-size:12px;color:#059669;font-weight:600"></span></div></div><pre id="sanLog" style="background:#f8fafc;border:1px solid #e2e8f0;padding:12px;border-radius:8px;font-size:12px;white-space:pre-wrap">Загрузка...</pre></div>
<div id="p5" class="card" style="display:none"><h3 style="margin-top:0">📋 Таблица Применения и Цифровая Доска (CozoDB 4D + Графовая БД)</h3>
<div id="remBox" style="background:#eef2ff;color:#3730a3;padding:8px 12px;border-radius:7px;font-size:12px;margin-bottom:10px"></div>
<table style="width:100%;border-collapse:collapse;font-size:12px;margin-bottom:12px"><tr style="background:#f1f5f9;text-align:left"><th style="padding:6px">Режим</th><th style="padding:6px">Назначение</th><th style="padding:6px">Параметры</th></tr>
<tr><td style="padding:6px"><b>dialog</b></td><td style="padding:6px">Быстрый диалог и Голос</td><td style="padding:6px">temp 0.25 • rep 1.05 • 90 tok</td></tr>
<tr><td style="padding:6px"><b>search</b></td><td style="padding:6px">Поиск фактов и Схема</td><td style="padding:6px">temp 0.05 • rep 1.00 • 80 tok</td></tr>
<tr><td style="padding:6px"><b>synth</b></td><td style="padding:6px">Инженерный синтез</td><td style="padding:6px">temp 0.10 • rep 1.05 • 120 tok</td></tr></table>
<div style="display:flex;gap:8px;margin-bottom:8px"><select id="spRole" style="padding:7px;border-radius:6px;border:1px solid #cbd5e1"><option>Основной</option><option>Архитектор</option><option>Летописец</option><option>Искатель</option></select>
<select id="spMode" style="padding:7px;border-radius:6px;border:1px solid #cbd5e1"><option value="dialog">dialog (Диалог)</option><option value="search">search (Поиск фактов)</option><option value="synth">synth (Синтез)</option></select>
<input id="spTxt" placeholder="Вопрос в единое пространство..." style="flex:1;padding:7px;border-radius:6px;border:1px solid #cbd5e1">
<button class="btn" onclick="askSp()">▶ Спросить</button></div>
<div id="spAns" style="display:none;background:#f8fafc;border:1px solid #cbd5e1;padding:10px;border-radius:7px;font-size:13px;margin-bottom:10px"></div>
<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px"><b>🧠 Живая Цифровая Доска (до 10 тезисов в ОЗУ):</b><button class="btn btn_g" onclick="flushBd()">💾 Сохранить в SurrealDB и очистить стол</button></div>
<pre id="bdLog" style="background:#f8fafc;border:1px solid #e2e8f0;padding:10px;border-radius:7px;font-size:12px;white-space:pre-wrap;max-height:220px;overflow:auto"></pre><div style="margin-top:12px;padding-top:12px;border-top:1px solid #e2e8f0"><div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:8px"><b style="font-size:13px;color:#0f172a">🌐 4D-сфера и 40K GoKAN (312D → OpenSCAD 4D)</b><span id="k4dBadge" style="font-size:11px;background:#eef2ff;color:#4f46e5;padding:3px 9px;border-radius:10px;font-weight:600">40 000 узлов KAN</span></div><div id="k4dGrid" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;margin-bottom:8px"></div><div style="display:flex;gap:8px"><input id="k4dQ" placeholder="Фраза для зондирования 4D-сферы и 40K GoKAN..." style="flex:1;padding:7px;border-radius:6px;border:1px solid #cbd5e1;font-size:12px"><button class="btn btn_s" onclick="probe4D()">🔭 Зондировать 4D</button></div></div></div><div style="margin-top:12px;padding-top:12px;border-top:1px solid #e2e8f0"><div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:8px"><b style="font-size:13px;color:#0f172a">🏢 Единое Оперативное Поле: 3 Отдела и 10 Комнат (TTL 2ч)</b><div style="display:flex;gap:6px;align-items:center"><span id="opBadge" style="font-size:11px;background:#ecfdf5;color:#059669;padding:3px 9px;border-radius:10px;font-weight:600">3 отдела • 10 комнат</span><button class="btn btn_s" style="padding:4px 9px;font-size:11px" onclick="loadOpField()">↻ Обновить</button></div></div><div id="opGrid" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;margin-bottom:8px"></div><div id="opRoomsList" style="display:grid;gap:6px;margin-bottom:8px;font-size:12px"></div><div style="display:flex;gap:8px"><input id="opOrderInp" placeholder="Команда полю на фоновый добор (детали, схема, сводка)..." style="flex:1;padding:7px;border-radius:6px;border:1px solid #cbd5e1;font-size:12px"><button class="btn btn_s" onclick="sendOpOrder()">📌 Поручить полю</button></div></div><div id="p6" class="card" style="display:none"><h3 style="margin-top:0">🎭 Пространство Свободы, Специализации и Плановый Штаб</h3>
<div id="roleGrid" style="display:grid;gap:12px;margin-bottom:14px"></div>
<div style="display:flex;gap:8px;margin-bottom:14px"><select id="rlSpk" style="padding:7px;border-radius:6px;border:1px solid #cbd5e1"><option>Архитектор</option><option>Летописец</option><option>Искатель</option></select>
<input id="rlQ" placeholder="Обращение к соратнику (с учётом включённой роли или в свободном режиме)..." style="flex:1;padding:7px;border-radius:6px;border:1px solid #cbd5e1">
<button class="btn" onclick="askRole()">✨ Обратиться</button></div>
<div id="rlOut" style="display:none;background:#f8fafc;border:1px solid #cbd5e1;padding:10px;border-radius:7px;font-size:13px;margin-bottom:14px"></div>
<div style="border-top:1px solid #e2e8f0;margin-top:14px;padding-top:10px"><b>➕ Создать или дополнить роль-специализацию в Графовой БД и CozoDB 4D:</b>
<div style="display:grid;grid-template-columns:1fr 1fr 140px;gap:6px;margin-top:6px">
<input id="nrCode" placeholder="Код латиницей (напр. db_builder)" style="padding:6px;border:1px solid #cbd5e1;border-radius:6px">
<input id="nrTitle" placeholder="Название (напр. Архитектор БД)" style="padding:6px;border:1px solid #cbd5e1;border-radius:6px">
<select id="nrMode" style="padding:6px;border:1px solid #cbd5e1;border-radius:6px"><option value="synth">synth (Синтез)</option><option value="search">search (Поиск)</option><option value="dialog">dialog (Диалог)</option></select></div>
<input id="nrDesc" placeholder="Описание задачи и назначения роли..." style="width:100%;margin-top:6px;padding:6px;border:1px solid #cbd5e1;border-radius:6px">
<input id="nrSkills" placeholder="Пошаговая последовательность сборки/навыков (Шаг 1 -> Шаг 2 -> ...)" style="width:100%;margin-top:6px;padding:6px;border:1px solid #cbd5e1;border-radius:6px">
<button class="btn btn_g" style="margin-top:6px" onclick="mkRole()">💾 Сохранить роль в графовую базу</button></div></div>
<div id="resBox" class="card" style="display:none;border-color:#a7f3d0;background:#ecfdf5;font-size:13px;font-weight:600;color:#065f46"></div>
<div id="p7" style="display:none"><div class="card" style="max-width:920px">
  <div style="display:flex;justify-content:space-between;align-items:center;padding-bottom:10px;margin-bottom:12px;border-bottom:1px solid #e2e8f0">
    <div><strong style="font-size:15px">🎙️ Озвучка 4D и Слух — Полная конфигурация Silero v5.6 RU + VAD</strong> <span style="font-size:11px;padding:2px 8px;border-radius:99px;background:#eef2ff;color:#4f46e5">OpenSCAD 4D</span></div>
    <span id="v4d_stat" class="pill">● Готов • 48 кГц</span>
  </div>
  <div style="font-size:11px;font-weight:700;color:#64748b;margin-bottom:6px">1. АКУСТИКА И SSML-ПРОСОДИЯ (SILERO V5_6_RU)</div>
  <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:8px;margin-bottom:12px">
    <div style="background:#f8fafc;padding:8px;border-radius:8px;border:1px solid #e2e8f0"><div style="font-size:10px;color:#64748b">СОРАТНИК / ГОЛОС</div><select id="v4d_spk" style="width:100%;margin-top:4px;padding:5px;border-radius:6px;border:1px solid #cbd5e1"><option value="Архитектор">Архитектор (aidar)</option><option value="Летописец">Летописец (eugene)</option><option value="Искатель">Искатель (xenia)</option><option value="Руководитель">Руководитель (baya)</option><option value="kseniya">Ксения (kseniya)</option></select></div>
    <div style="background:#f8fafc;padding:8px;border-radius:8px;border:1px solid #e2e8f0"><div style="font-size:10px;color:#64748b">ВЫСОТА ТОНА (PITCH)</div><select id="v4d_pitch" style="width:100%;margin-top:4px;padding:5px;border-radius:6px;border:1px solid #cbd5e1"><option value="medium">medium (Норма)</option><option value="low">low (Ниже)</option><option value="x-low">x-low (Глубокий)</option><option value="high">high (Выше)</option><option value="x-high">x-high (Высокий)</option></select></div>
    <div style="background:#f8fafc;padding:8px;border-radius:8px;border:1px solid #e2e8f0"><div style="font-size:10px;color:#64748b">ИНТОНАЦИЯ / РЕЖИМ</div><select id="v4d_mode" style="width:100%;margin-top:4px;padding:5px;border-radius:6px;border:1px solid #cbd5e1"><option value="live">live (Живая беседа)</option><option value="calm">calm (Спокойный анализ)</option><option value="fast">fast (Энергичный доклад)</option></select></div>
    <div style="background:#f8fafc;padding:8px;border-radius:8px;border:1px solid #e2e8f0"><div style="font-size:10px;color:#64748b">ЧАСТОТА (SAMPLE_RATE)</div><select id="v4d_sr" style="width:100%;margin-top:4px;padding:5px;border-radius:6px;border:1px solid #cbd5e1"><option value="48000">48 000 Гц (Студия)</option><option value="24000">24 000 Гц</option><option value="8000">8 000 Гц</option></select></div>
    <div style="background:#f8fafc;padding:8px;border-radius:8px;border:1px solid #e2e8f0"><div style="font-size:10px;color:#64748b">ТЕМП (RATE): <b id="v4d_rv">1.0</b>x</div><input id="v4d_rate" type="range" min="0.7" max="1.4" step="0.05" value="1.0" oninput="document.getElementById('v4d_rv').textContent=this.value" style="width:100%;margin-top:6px"></div>
    <div style="background:#f8fafc;padding:8px;border-radius:8px;border:1px solid #e2e8f0"><div style="font-size:10px;color:#64748b">ПАУЗА (BREAK): <b id="v4d_pv">250</b> мс</div><input id="v4d_pause" type="range" min="0" max="800" step="50" value="250" oninput="document.getElementById('v4d_pv').textContent=this.value" style="width:100%;margin-top:6px"></div>
    <div style="background:#f8fafc;padding:8px;border-radius:8px;border:1px solid #e2e8f0"><div style="font-size:10px;color:#64748b">ГРОМКОСТЬ: <b id="v4d_vv">100</b>%</div><input id="v4d_vol" type="range" min="20" max="100" step="5" value="100" oninput="document.getElementById('v4d_vv').textContent=this.value" style="width:100%;margin-top:6px"></div>
  </div>
  <div style="font-size:11px;font-weight:700;color:#64748b;margin-bottom:6px">2. ФОНЕТИКА V5_6_RU И СЛУХ SILERO VAD (SILERO_VAD.ONNX)</div>
  <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:8px;margin-bottom:12px">
    <div style="background:#f8fafc;padding:8px;border-radius:8px;border:1px solid #e2e8f0;font-size:12px;display:grid;gap:4px">
      <label><input type="checkbox" id="v4d_acc" checked> <b>put_accent</b> (Ударения)</label>
      <label><input type="checkbox" id="v4d_yo" checked> <b>put_yo</b> (Буква «ё»)</label>
    </div>
    <div style="background:#f8fafc;padding:8px;border-radius:8px;border:1px solid #e2e8f0;font-size:12px;display:grid;gap:4px">
      <label><input type="checkbox" id="v4d_sh" checked> <b>put_stress_homo</b> (Омографы)</label>
      <label><input type="checkbox" id="v4d_yh" checked> <b>put_yo_homo</b> (Омографы «ё»)</label>
    </div>
    <div style="background:#f8fafc;padding:8px;border-radius:8px;border:1px solid #e2e8f0"><div style="font-size:10px;color:#64748b">ПОРОГ VAD (THRESHOLD): <b id="v4d_tv">0.50</b></div><input id="v4d_vad_th" type="range" min="0.1" max="0.9" step="0.05" value="0.50" oninput="document.getElementById('v4d_tv').textContent=this.value" style="width:100%;margin-top:6px"></div>
    <div style="background:#f8fafc;padding:8px;border-radius:8px;border:1px solid #e2e8f0"><div style="font-size:10px;color:#64748b">ТИШИНА VAD: <b id="v4d_sv">300</b> мс</div><input id="v4d_vad_sil" type="range" min="100" max="1000" step="50" value="300" oninput="document.getElementById('v4d_sv').textContent=this.value" style="width:100%;margin-top:6px"></div>
  </div>
  <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px">
    <input id="v4d_txt" value="Сфера 4D, соратники и 40 тысяч ромашек KAN звучат в полном согласии!" style="flex:1;min-width:240px;padding:8px 12px;border-radius:7px;border:1px solid #cbd5e1">
    <button class="btn" onclick="v4dSpeak()">▶ Озвучить 4D</button>
    <button class="btn" style="background:#dc2626" onclick="v4dStop()">🛑 Перебить (VAD)</button>
  </div>
  <div id="v4d_info" style="font-size:12px;color:#475569;background:#f8fafc;padding:8px 10px;border-radius:7px;border:1px solid #e2e8f0">Координаты 4D: ожидание импульса...</div>
</div></div>
<div id="p8" class="card" style="display:none"><h3 style="margin-top:0">⚙️ Внешние настройки проекта (configs/*.json)</h3><p style="font-size:13px;color:#475569;margin-top:0">Все настройки вынесены из скомпилированного Go-кода в папку configs/ и применяются на лету без пересборки.</p><div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px"><select id="deptCfgSel" onchange="loadCfgList()" style="padding:7px;border-radius:7px;border:1px solid #cbd5e1;font-weight:600">
<option value="main_hub">🏛️ Основной (main_hub :8200)</option>
<option value="dept_01_fast">1. Отдел 1 (:8201)</option>
<option value="dept_02_extract">2. Отдел 2 (:8202)</option>
<option value="dept_03_granite">3. Отдел 3 (:8203)</option>
<option value="dept_04_gemma">4. Отдел 4 (:8204)</option>
<option value="dept_05_smollm">5. Отдел 5 (:8205)</option>
<option value="dept_06_advisor">6. Отдел 6 (:8206)</option>
<option value="dept_07_reserve">7. Резерв А (:8207)</option>
<option value="dept_08_reserve">8. Резерв Б (:8208)</option>
<option value="dept_09_reserve">9. Резерв В (:8209)</option>
<option value="dept_10_reserve">10. Резерв Г (:8210)</option>
</select> <select id="cfgSel" onchange="loadCfg(this.value)" style="padding:8px;border-radius:7px;border:1px solid #cbd5e1;min-width:220px"></select><button class="btn btn_s" onclick="initCfgs()">↻ Обновить список</button><input id="newCfg" placeholder="Новый файл (напр. extra.json)" style="padding:8px;border-radius:7px;border:1px solid #cbd5e1"><button class="btn btn_s" onclick="mkCfg()">+ Создать</button></div><div id="cfgHead" style="font-size:12px;font-weight:600;color:#4f46e5;margin-bottom:6px">Файл не выбран</div><textarea id="cfgBox" style="width:100%;min-height:340px;font-family:monospace;font-size:13px;padding:10px;border-radius:8px;border:1px solid #cbd5e1;background:#f8fafc"></textarea><div style="display:flex;gap:10px;align-items:center;margin-top:10px"><button class="btn btn_g" onclick="saveCfg()">💾 Сохранить и применить</button><span id="cfgStatus" style="font-size:13px"></span></div></div></div></div><script>
let v4dQ=[],v4dPlaying=false,v4dAudio=null;
function v4dStop(){v4dQ=[];if(v4dAudio){v4dAudio.pause();v4dAudio=null}v4dPlaying=false;fetch('/api/voice/4d_stop',{method:'POST'}).catch(()=>{});const i=document.getElementById('v4d_info');if(i)i.textContent='⏹ Перебито (VAD).'}
function v4dNext(){if(v4dPlaying||!v4dQ.length)return;v4dPlaying=true;const vol=(+document.getElementById('v4d_vol').value||100)/100;v4dAudio=new Audio('data:audio/wav;base64,'+v4dQ.shift());v4dAudio.volume=Math.max(0.05,Math.min(1,vol));v4dAudio.onended=()=>{v4dPlaying=false;const p=+document.getElementById('v4d_pause').value||0;setTimeout(v4dNext,p)};v4dAudio.play().catch(()=>{v4dPlaying=false})}
async function v4dSpeak(){
 const t=document.getElementById('v4d_txt').value.trim();if(!t)return;
 const info=document.getElementById('v4d_info');info.textContent='⏳ Синтез Silero 4D...';
 try{
  const d=await (await fetch('/api/voice/4d_speak',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({speaker:'Архитектор',text:t})})).json();
  const c=d.state.coord_4d||{};
  info.innerHTML='<b>4D:</b> X='+c.x+' • Y='+c.y+' • Z='+c.z+' • R='+c.radius+' | голос <b>'+d.state.voice+'</b> • темп '+d.state.rate+' • '+d.state.audio_duration_ms+' мс';
  v4dQ=[];if(v4dAudio){v4dAudio.pause();v4dAudio=null}v4dPlaying=false;
  const r=await fetch('/api/voice/stream',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:t,speaker:d.state.voice||'aidar',mode:'live',rate:1})});
  const rd=r.body.getReader(),dec=new TextDecoder();let b='';
  while(true){const {done,value}=await rd.read();if(done)break;b+=dec.decode(value,{stream:true});const ls=b.split('\n');b=ls.pop();for(const l of ls)if(l.trim()){try{const o=JSON.parse(l);if(o.wav_b64){v4dQ.push(o.wav_b64);v4dNext()}}catch(e){}}}
 }catch(e){info.textContent='Ошибка: '+e}
}
function tab(n){for(let i=0;i<=8;i++){const pe=document.getElementById('p'+i),me=document.getElementById('m'+i);if(pe)pe.style.display=i===n?'block':'none';if(me)me.classList.toggle('act',i===n)}upd()}
async function upd(){try{const r=await fetch('/api/sanitar/status');const d=await r.json();document.getElementById('ramP').innerText='Свободно ОЗУ: '+d.free_mem_mb+' МБ';document.getElementById('sanLog').innerText=JSON.stringify(d,null,2);fetch('/api/space/table').then(x=>x.json()).then(t=>{document.getElementById('remBox').innerText=t.env_reminder});fetch('/api/space/board').then(x=>x.json()).then(b=>{document.getElementById('bdLog').innerText=JSON.stringify(b.history||[],null,2)})}catch(e){}}
async function run(mode){const b=document.getElementById('resBox');b.style.display='block';b.innerText='⏳ Выполняется операция...';const r=await fetch('/api/launcher/action',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode})});const d=await r.json();b.innerText='✅ '+d.message+' (Свободно ОЗУ: '+d.free_mb+' МБ)';upd()}
async function askSp(){const q=document.getElementById('spTxt').value.trim();if(!q)return;const a=document.getElementById('spAns');a.style.display='block';a.innerText='⏳ Думаю по таблице...';const r=await fetch('/api/space/ask',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode:document.getElementById('spMode').value,speaker:document.getElementById('spRole').value,prompt:q})});const d=await r.json();a.innerHTML='<b>'+d.speaker+' ('+d.latency_ms+' мс):</b> '+d.reply+' <button class="btn btn_o2" style="padding:3px 8px;font-size:11px;margin-left:6px" onclick="saySp(this.dataset.t)" data-t="'+d.reply.replace(/"/g,'&quot;')+'">🔊 Озвучить</button>';upd()}
async function saySp(t){const r=await fetch('/api/voice/stream',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:t,speaker:'eugene',mode:'live',rate:1.0})});const rd=r.body.getReader(),dec=new TextDecoder();let b='',q=[],pl=false;function nx(){if(pl||!q.length)return;pl=true;const au=new Audio('data:audio/wav;base64,'+q.shift());au.onended=()=>{pl=false;nx()};au.play()}while(true){const{done,value}=await rd.read();if(done)break;b+=dec.decode(value,{stream:true});const ls=b.split('\n');b=ls.pop();for(const l of ls)if(l.trim()){const o=JSON.parse(l);if(o.wav_b64){q.push(o.wav_b64);nx()}}}}
async function flushBd(){const r=await fetch('/api/space/flush',{method:'POST'});const d=await r.json();alert('Сохранено в SurrealDB (wisdom_library): '+d.saved+' тезисов');upd()}
async function mkRole(){const body={code:document.getElementById('nrCode').value,title:document.getElementById('nrTitle').value,mode:document.getElementById('nrMode').value,desc:document.getElementById('nrDesc').value,skills:document.getElementById('nrSkills').value};await fetch('/api/roles/create',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});loadRoles()}
window._specs={};window._active={};window._tasks=[];window._selRole={"Архитектор":"installer","Летописец":"archivist","Искатель":"sysadmin"};
function editRl(rc){const s=window._specs[rc];if(!s)return;document.getElementById('nrCode').value=s.code||'';document.getElementById('nrTitle').value=s.title||'';document.getElementById('nrMode').value=s.mode||'synth';document.getElementById('nrDesc').value=s.desc||'';document.getElementById('nrSkills').value=s.skills||''}
function togDrop(i){const el=document.getElementById('dd_'+i);el.style.display=(el.style.display==='none')?'block':'none'}
function pickRow(spk,i,rc){window._selRole[spk]=rc;document.getElementById('dd_'+i).style.display='none';renderRoles()}
async function setRl(speaker,role){await fetch('/api/roles/switch',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({speaker,role})});loadRoles()}
function renderRoles(){const g=document.getElementById('roleGrid');g.innerHTML='';const keys=Object.keys(window._specs);['Архитектор','Летописец','Искатель'].forEach((spk,idx)=>{const cur=window._active[spk]||'main';const isSp=(cur!=='main');const curS=window._specs[cur]||window._specs['main']||{};const sel=window._selRole[spk]||(isSp?cur:'installer');const selS=window._specs[sel]||curS;const br=window._tasks.filter(t=>t.role_code===cur).map(t=>'['+t.stage+'] '+t.title).join(' -> ');let rows='';for(const rc of keys){if(rc==='main')continue;const s=window._specs[rc];rows+='<tr data-s="'+spk+'" data-i="'+idx+'" data-r="'+rc+'" onclick="pickRow(this.dataset.s,this.dataset.i,this.dataset.r)" style="cursor:pointer;border-bottom:1px solid #e2e8f0;background:'+(rc===sel?'#eff6ff':'#fff')+'"><td style="padding:6px"><b>'+s.title+'</b> ('+s.code+')</td><td style="padding:6px">'+(s.desc||'')+'</td><td style="padding:6px;color:#059669">'+(s.skills||'')+'</td><td style="padding:6px"><button class="btn btn_s" style="padding:2px 6px" data-r="'+rc+'" onclick="event.stopPropagation();editRl(this.dataset.r)">✏️</button></td></tr>'}const stBg=isSp?'#dbeafe;color:#1e40af':'#f1f5f9;color:#475569';const stTx=isSp?('🛠️ УМЕЛЕЦ ('+curS.title+')'):'🌿 ОБЫЧНЫЙ (Свободен от ролей)';const brH=br?('<div style="margin-top:3px;color:#0f172a">📌 Ветка заданий в графе: '+br+'</div>'):'';g.innerHTML+='<div style="padding:12px;border:1px solid #cbd5e1;border-radius:9px;background:#fff"><div style="font-size:12px;margin-bottom:8px;padding:6px 10px;border-radius:6px;background:'+stBg+'"><b>'+spk+'</b> • Состояние: <b>'+stTx+'</b>'+brH+'</div><div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap"><div style="position:relative;flex:1;min-width:240px"><div onclick="togDrop('+idx+')" style="padding:7px 10px;border:1px solid #cbd5e1;border-radius:6px;background:#fff;cursor:pointer;display:flex;justify-content:space-between"><span><b>'+(selS.title||'Выбрать роль...')+'</b></span><span>▼ Таблица ролей</span></div><div id="dd_'+idx+'" style="display:none;position:absolute;left:0;top:38px;z-index:30;width:760px;max-width:85vw;min-width:340px;height:260px;min-height:140px;resize:both;overflow:auto;background:#fff;border:1px solid #94a3b8;border-radius:8px;box-shadow:0 10px 28px rgba(0,0,0,0.16)"><table style="width:100%;border-collapse:collapse;font-size:12px"><tr style="background:#f1f5f9;text-align:left"><th style="padding:6px">Специализация</th><th style="padding:6px">Описание</th><th style="padding:6px">Навыки</th><th style="padding:6px"></th></tr>'+rows+'</table></div></div><button class="btn '+(isSp?'btn_g':'')+'" data-s="'+spk+'" onclick="setRl(this.dataset.s,window._selRole[this.dataset.s])">🛠️ Умелец (Включено)</button><button class="btn '+(!isSp?'btn_g':'btn_s')+'" data-s="'+spk+'" onclick="setRl(this.dataset.s,"main")">🌿 Обычный (Отключено)</button></div></div>'})}
async function loadRoles(){try{const d=await(await fetch('/api/roles/state')).json();window._specs=d.specs||{};window._active=d.active||{};try{const p=await(await fetch('/api/plan/board')).json();const blk=p.raw||[];window._tasks=(blk.length>2&&blk.at(2).result)?blk.at(2).result:[]}catch(e){window._tasks=[]}renderRoles()}catch(e){}}
async function addPlanTask(){const title=document.getElementById("plTitle").value.trim();if(!title)return;await fetch("/api/plan/add",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({title,role_code:document.getElementById("plRole").value,kaizen_note:document.getElementById("plNote").value})});document.getElementById("plTitle").value="";loadRoles();}
async function loadCPU(){try{const d=await(await fetch("/api/system/cpu_limit")).json();const x=d.config&&d.config.cpu_limit_pct;if(x&&document.getElementById("cpuPct"))document.getElementById("cpuPct").value=String(x);if(document.getElementById("cpuBadge"))document.getElementById("cpuBadge").textContent=x+"% от "+(d.cores||4)+" ядер";}catch(e){}}
async function saveCPU(){const pct=parseInt(document.getElementById("cpuPct").value,10);const d=await(await fetch("/api/system/cpu_limit",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({pct:pct})})).json();if(document.getElementById("cpuMsg"))document.getElementById("cpuMsg").textContent=d.message||"OK";loadCPU();}
async function probe4D(){try{const q=(document.getElementById("k4dQ").value||"center");const k=await(await fetch("/api/kan/4d_sphere?q="+encodeURIComponent(q))).json();const c=await(await fetch("/api/symbiosis/state")).json();const d=k.coord||{};document.getElementById("k4dBadge").textContent="Источник: "+d.source+" • Колоний: "+(c.colonies||0);const g=document.getElementById("k4dGrid");g.innerHTML="";new Array("X/Y/Z: "+d.x+", "+d.y+", "+d.z,"Зона: R="+d.radius+" ("+d.zone+")","GoKAN: Узел #"+d.kan_node,"Симбиоз: "+(c.bonds||0)+" связей").forEach(function(t){const el=document.createElement("div");el.style.cssText="background:#f8fafc;border:1px solid #e2e8f0;padding:8px;border-radius:7px;font-weight:600";el.textContent=t;g.appendChild(el);});}catch(e){}}
async function loadOpField(){try{const d=await(await fetch("/api/field/rooms")).json();const rms=d.rooms||[],d1=d.dept_1_dialog||[],d2=d.dept_2_content||[],d3=d.dept_3_planning||[];const b=document.getElementById("opBadge");if(b)b.textContent="Комнат: "+rms.length+"/10 (TTL 2ч)";const g=document.getElementById("opGrid");if(g){g.innerHTML="";new Array("Комнаты: "+rms.length+"/10","Отдел 1 (Диалог): "+d1.length,"Отдел 2 (Контент): "+d2.length,"Отдел 3 (План 80%): "+d3.length).forEach(function(t){const c=document.createElement("div");c.style.cssText="background:#f8fafc;border:1px solid #e2e8f0;padding:8px;border-radius:7px;font-weight:600";c.textContent=t;g.appendChild(c);});}const rl=document.getElementById("opRoomsList");if(rl){rl.innerHTML="";rms.forEach(function(r){const p=d3.find(function(x){return x.room===r.room_id});const c=document.createElement("div");c.style.cssText="background:#f8fafc;border-left:3px solid #10b981;padding:7px 10px;border-radius:6px";c.textContent=(r.room_id||"room")+": "+(r.topic||"")+" — "+(p&&p.forecast_80?p.forecast_80:"Прогноз 80% готов");rl.appendChild(c);});}}catch(e){}}
async function sendOpOrder(){const i=document.getElementById("opOrderInp"),t=i&&i.value.trim();if(!t)return;i.value="";await fetch("/api/field/order",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({task:t})});setTimeout(loadOpField,1200);}
loadCPU();probe4D();loadOpField();setInterval(loadOpField,8000);loadRoles();upd();setInterval(upd,5000);

async function loadDeptsV3(){
  const g=document.getElementById('deptsGrid'); if(!g) return;
  const r=await fetch('/api/v3/status'); const d=await r.json();
  g.innerHTML=(d.depts||[]).map(x=>{
    const s=x.spec; const on=x.running;
    return '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 12px;margin-bottom:6px;border:1px solid '+(on?'#10b981':'#e2e8f0')+';background:'+(on?'#ecfdf5':'#f8fafc')+';border-radius:8px">'
      +'<div><b>'+s.title+'</b> <small>(:'+s.http_port+' / LLM :'+s.llm_port+')</small></div>'
      +'<div><button class="btn btn_g" style="padding:4px 9px;font-size:12px" onclick="opDeptV3(\''+s.id+'\',\'start\')">▶ Пуск</button> '
      +'<button class="btn btn_s" style="padding:4px 9px;font-size:12px" onclick="opDeptV3(\''+s.id+'\',\'stop\')">⏹ Стоп</button></div></div>';
  }).join('');
}
async function opDeptV3(id,op){await fetch('/api/v3/dept/'+id+'/'+op,{method:'POST'}); setTimeout(loadDeptsV3,800);}
async function sleepAllV3(){
  const r=await fetch('/api/v3/status'); const d=await r.json();
  for(const x of (d.depts||[])){ if(x.running) await fetch('/api/v3/dept/'+x.spec.id+'/stop',{method:'POST'}); }
  setTimeout(loadDeptsV3,600);
}
setTimeout(loadDeptsV3,500);
</script>
</body></html>`
