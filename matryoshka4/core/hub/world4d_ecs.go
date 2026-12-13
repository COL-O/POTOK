package main

import (
	"encoding/json"
	"fmt"
	"math"
	"net/http"
	"os"
	"sort"
	"strings"
	"sync"
	"time"
)

type World4DECSConfig struct {
	Enabled             bool     `json:"enabled"`
	TickMs              int      `json:"tick_ms"`
	LinkRadiusNorm      float64  `json:"link_radius_norm"`
	DriftSpeed          float64  `json:"drift_speed"`
	MaxHistorySnapshots int      `json:"max_history_snapshots"`
	Tables              []string `json:"tables"`
}

func loadWorld4DECSConfig() World4DECSConfig {
	cfg := World4DECSConfig{Enabled: true, TickMs: 50, LinkRadiusNorm: 0.68, DriftSpeed: 0.018, MaxHistorySnapshots: 60,
		Tables: []string{"boot_pack", "thought_node", "wisdom_library", "plan_task", "plan_directive", "model_notebooks", "symbiosis"}}
	if b, err := os.ReadFile(hubPath("configs", "world4d_ecs.json")); err == nil {
		_ = json.Unmarshal(b, &cfg)
	}
	if cfg.TickMs < 20 {
		cfg.TickMs = 50
	}
	if cfg.LinkRadiusNorm <= 0 {
		cfg.LinkRadiusNorm = 0.68
	}
	return cfg
}

type Vec4Norm struct {
	X float64 `json:"x"`
	Y float64 `json:"y"`
	Z float64 `json:"z"`
	W float64 `json:"w"`
}

func (a Vec4Norm) Sub(b Vec4Norm) Vec4Norm {
	return Vec4Norm{a.X - b.X, a.Y - b.Y, a.Z - b.Z, a.W - b.W}
}
func (a Vec4Norm) Len() float64 { return math.Sqrt(a.X*a.X + a.Y*a.Y + a.Z*a.Z + a.W*a.W) }

type World4DEntity struct {
	EID     int      `json:"eid"`
	DocID   string   `json:"doc_id"`
	Table   string   `json:"table"`
	Title   string   `json:"title"`
	Zone    string   `json:"zone"`
	Source  string   `json:"source"`
	KanNode int      `json:"kan_node"`
	Pos     Vec4Norm `json:"pos"`
	Energy  float64  `json:"energy"`
	Links   []int    `json:"links"`
}
type World4DECS struct {
	mu                                     sync.RWMutex
	tick                                   uint64
	paused                                 bool
	phase                                  float64
	docIDs, tables, titles, zones, sources []string
	kanNodes                               []int
	pos, anchor                            []Vec4Norm
	energy                                 []float64
	links                                  [][]int
}

var world4DECS = &World4DECS{}

func tableToWLayer(t string) float64 {
	switch t {
	case "boot_pack":
		return -0.82
	case "wisdom_library":
		return -0.45
	case "thought_node", "model_notebooks":
		return -0.05
	case "plan_directive", "plan_task":
		return 0.42
	case "symbiosis":
		return 0.82
	default:
		return 0
	}
}
func (w *World4DECS) SyncFromNativeDB() int {
	cfg := loadWorld4DECSConfig()
	rMax := loadVector4DCfg().SphereRadius
	if rMax <= 0 {
		rMax = 1000
	}
	var dIDs, tbls, ttls, zns, srcs []string
	var kns []int
	var pos, anc []Vec4Norm
	var en []float64
	for _, tbl := range cfg.Tables {
		wBase := tableToWLayer(tbl)
		for idx, rec := range dbGetTable("amber/society", tbl) {
			id := strField(rec, "id")
			if id == "" {
				id = fmt.Sprintf("%s:%d", tbl, idx)
			}
			ttl := strField(rec, "title", "name", "object", "goal", "news")
			if ttl == "" {
				ttl = id
			}
			txt := cardText(rec)
			if txt == "" {
				txt = ttl
			}
			c4 := compute4DCoord(txt)
			wVal := math.Max(-0.96, math.Min(0.96, wBase+math.Sin(float64(idx)*1.37+float64(c4.KanNode%17)*0.41)*0.11))
			n4 := Vec4Norm{X: math.Max(-1, math.Min(1, c4.X/rMax)), Y: math.Max(-1, math.Min(1, c4.Y/rMax)), Z: math.Max(-1, math.Min(1, c4.Z/rMax)), W: wVal}
			dIDs = append(dIDs, id)
			tbls = append(tbls, tbl)
			ttls = append(ttls, ttl)
			zns = append(zns, c4.Zone)
			srcs = append(srcs, c4.Source)
			kns = append(kns, c4.KanNode)
			pos = append(pos, n4)
			anc = append(anc, n4)
			en = append(en, 0.6)
		}
	}
	w.mu.Lock()
	w.docIDs, w.tables, w.titles, w.zones, w.sources, w.kanNodes = dIDs, tbls, ttls, zns, srcs, kns
	w.pos, w.anchor, w.energy, w.links = pos, anc, en, make([][]int, len(dIDs))
	w.rebuildLinksLocked(cfg.LinkRadiusNorm)
	n := len(dIDs)
	w.mu.Unlock()
	recordObserve("world4d", "INFO", fmt.Sprintf("4D ECS sync: %d entities", n), 0)
	return n
}
func (w *World4DECS) rebuildLinksLocked(r float64) {
	for i := range w.docIDs {
		w.links[i] = w.links[i][:0]
		for j := i + 1; j < len(w.docIDs); j++ {
			if w.pos[i].Sub(w.pos[j]).Len() <= r {
				w.links[i] = append(w.links[i], j)
				if len(w.links[i]) >= 6 {
					break
				}
			}
		}
	}
}
func (w *World4DECS) Step(cfg World4DECSConfig) {
	w.mu.Lock()
	defer w.mu.Unlock()
	if w.paused || len(w.docIDs) == 0 {
		return
	}
	w.tick++
	w.phase += 0.035
	a := cfg.DriftSpeed
	for i := range w.docIDs {
		fi := float64(i)
		p0 := w.anchor[i]
		w.pos[i] = Vec4Norm{p0.X + math.Sin(w.phase+fi*0.7)*a, p0.Y + math.Cos(w.phase*0.9+fi*1.1)*a, p0.Z + math.Sin(w.phase*0.8+fi*1.5)*a, p0.W + math.Cos(w.phase*0.5+fi*0.4)*a*0.35}
		w.energy[i] = 0.58 + (w.energy[i]-0.58)*0.988
	}
	if w.tick%15 == 0 {
		w.rebuildLinksLocked(cfg.LinkRadiusNorm)
	}
}

type Radar4DItem struct {
	Entity   World4DEntity `json:"entity"`
	Distance float64       `json:"distance"`
}

func (w *World4DECS) PulseQuery(q string, ws float64) int {
	hit := map[string]bool{}
	if strings.TrimSpace(q) != "" {
		for _, h := range coreDB.SpreadActivation(q, true) {
			if id, ok := h["id"].(string); ok {
				hit[id] = true
			}
		}
	}
	w.mu.Lock()
	defer w.mu.Unlock()
	n := 0
	for i, id := range w.docIDs {
		ql := strings.ToLower(strings.TrimSpace(q))
		if hit[id] || (ql != "" && (strings.Contains(strings.ToLower(w.titles[i]), ql) || strings.Contains(strings.ToLower(w.tables[i]), ql))) || (ql == "" && math.Abs(w.pos[i].W-ws) <= 0.3) {
			w.energy[i] = 2.2
			n++
		}
	}
	return n
}
func (w *World4DECS) RadarNearest(ws float64, k int) []Radar4DItem {
	w.mu.RLock()
	defer w.mu.RUnlock()
	t := Vec4Norm{0, 0, 0, ws}
	out := make([]Radar4DItem, len(w.docIDs))
	for i := range w.docIDs {
		out[i] = Radar4DItem{Entity: World4DEntity{EID: i, DocID: w.docIDs[i], Table: w.tables[i], Title: w.titles[i], Zone: w.zones[i], Source: w.sources[i], KanNode: w.kanNodes[i], Pos: w.pos[i], Energy: w.energy[i]}, Distance: math.Round(w.pos[i].Sub(t).Len()*1000) / 1000}
	}
	sort.Slice(out, func(i, j int) bool { return out[i].Distance < out[j].Distance })
	if k > len(out) {
		k = len(out)
	}
	return out[:k]
}
func registerWorld4DECS(mux *http.ServeMux) {
	go func() {
		select {
		case <-systemReadyCh:
		case <-time.After(20 * time.Second):
			// страховка: даже без прогрева показываем мир из нативной БД
		}
		world4DECS.SyncFromNativeDB()
		for {
			c := loadWorld4DECSConfig()
			if c.Enabled {
				world4DECS.Step(c)
			}
			time.Sleep(time.Duration(c.TickMs) * time.Millisecond)
		}
	}()
	mux.HandleFunc("GET /api/world4d/state", func(rw http.ResponseWriter, r *http.Request) {
		world4DECS.mu.RLock()
		ents := make([]World4DEntity, len(world4DECS.docIDs))
		for i := range world4DECS.docIDs {
			ents[i] = World4DEntity{EID: i, DocID: world4DECS.docIDs[i], Table: world4DECS.tables[i], Title: world4DECS.titles[i], Zone: world4DECS.zones[i], Source: world4DECS.sources[i], KanNode: world4DECS.kanNodes[i], Pos: world4DECS.pos[i], Energy: world4DECS.energy[i], Links: append([]int(nil), world4DECS.links[i]...)}
		}
		resp := map[string]any{"ok": true, "tick": world4DECS.tick, "paused": world4DECS.paused, "count": len(ents), "entities": ents}
		world4DECS.mu.RUnlock()
		rw.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(rw).Encode(resp)
	})
	mux.HandleFunc("POST /api/world4d/sync", func(rw http.ResponseWriter, r *http.Request) {
		_ = json.NewEncoder(rw).Encode(map[string]any{"ok": true, "synced": world4DECS.SyncFromNativeDB()})
	})
	mux.HandleFunc("POST /api/world4d/pulse", func(rw http.ResponseWriter, r *http.Request) {
		var q struct {
			Query  string  `json:"query"`
			WSlice float64 `json:"w_slice"`
		}
		_ = json.NewDecoder(r.Body).Decode(&q)
		_ = json.NewEncoder(rw).Encode(map[string]any{"ok": true, "boosted": world4DECS.PulseQuery(q.Query, q.WSlice)})
	})
	mux.HandleFunc("POST /api/world4d/radar", func(rw http.ResponseWriter, r *http.Request) {
		var q struct {
			WSlice float64 `json:"w_slice"`
			K      int     `json:"k"`
		}
		_ = json.NewDecoder(r.Body).Decode(&q)
		if q.K <= 0 {
			q.K = 6
		}
		_ = json.NewEncoder(rw).Encode(map[string]any{"ok": true, "nearest": world4DECS.RadarNearest(q.WSlice, q.K)})
	})
	mux.HandleFunc("POST /api/world4d/toggle_pause", func(rw http.ResponseWriter, r *http.Request) {
		world4DECS.mu.Lock()
		world4DECS.paused = !world4DECS.paused
		p := world4DECS.paused
		world4DECS.mu.Unlock()
		_ = json.NewEncoder(rw).Encode(map[string]any{"ok": true, "paused": p})
	})
	mux.HandleFunc("GET /ui/world4d.js", func(rw http.ResponseWriter, r *http.Request) {
		rw.Header().Set("Content-Type", "application/javascript; charset=utf-8")
		http.ServeFile(rw, r, hubPath("configs", "world4d.js"))
	})
	mux.HandleFunc("GET /ui/world4d", func(rw http.ResponseWriter, r *http.Request) {
		rw.Header().Set("Content-Type", "text/html; charset=utf-8")
		http.ServeFile(rw, r, hubPath("configs", "world4d_light.html"))
	})
}

const world4DPageHTML = `<!doctype html><html lang="ru"><head><meta charset="utf-8">
<title>4D-Мир Варанаси</title><style>
body{margin:0;font-family:system-ui;background:#f5f7fa;color:#1e293b;display:flex;height:100vh;overflow:hidden}
#l{flex:1;position:relative;background:radial-gradient(#fff,#e6ecf4);cursor:grab}#l:active{cursor:grabbing}
canvas{width:100%;height:100%;display:block}
#t{position:absolute;top:12px;left:16px;background:rgba(255,255,255,.94);padding:8px 14px;border-radius:10px;border:1px solid #d8e1eb;font-size:13px}
#t a{color:#2563eb;text-decoration:none;font-weight:600}
#hint{position:absolute;bottom:12px;left:16px;background:rgba(255,255,255,.92);padding:7px 12px;border-radius:8px;border:1px solid #d8e1eb;font-size:12px;color:#475569}
#p{width:385px;background:#fff;border-left:1px solid #d8e1eb;padding:14px;overflow-y:auto;display:flex;flex-direction:column;gap:9px}
.c{background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:10px}
label{display:block;font-size:12px;font-weight:600;color:#475569;margin-bottom:4px}
input[type=range],input[type=text]{width:100%;box-sizing:border-box}
input[type=text]{padding:6px 8px;border:1px solid #cbd5e1;border-radius:6px;margin-bottom:6px}
button{background:#2563eb;color:#fff;border:none;border-radius:7px;padding:7px 10px;font-weight:600;cursor:pointer;width:100%;margin-top:4px;font-size:12px}
button.g{background:#059669}button.s{background:#475569}
.st{font-size:12px;display:flex;justify-content:space-between;margin-bottom:2px}
.it{background:#fff;border:1px solid #e2e8f0;border-radius:6px;padding:6px;margin-top:5px;font-size:12px;cursor:pointer}
.it:hover{border-color:#2563eb}</style></head><body>
<div id="l"><div id="t"><a href="/ui">← Пульт</a> | <a href="/ui/planning">Штаб</a> | <b>4D-Сфера & ECS (Полёт в объёме)</b></div>
<canvas id="c"></canvas>
<div id="hint"><b>Навигация:</b> Колёсико — полёт вперёд/назад | ЛКМ — обзор | ПКМ — сдвиг | Двойной клик — полёт к узлу</div></div>
<div id="p"><h3 style="margin:0;font-size:16px">4D-Пространство (X, Y, Z, W)</h3>
<div class="c"><div class="st"><span>Тик ECS / Узлов:</span><b id="tk">0 / 0</b></div>
<div class="st"><span>Срез W / Простор объёма:</span><b id="wv">0.00 / 2.4x</b></div></div>
<div class="c"><label>Глубина полёта (вход внутрь объёма):</label><input id="zm" type="range" min="0.4" max="16.0" step="0.1" value="1.8">
<label style="margin-top:6px">Расширение объёма (Простор между узлами):</label><input id="sp" type="range" min="0.8" max="6.0" step="0.1" value="2.4">
<label style="margin-top:6px">Срез W (-1 Канон → +1 Симбиоз):</label><input id="sw" type="range" min="-1" max="1" step="0.02" value="0">
<label style="margin-top:6px">Поворот 4D (XW / YW):</label><input id="r4" type="range" min="-3.14" max="3.14" step="0.05" value="0.35">
<div style="display:flex;gap:8px;align-items:center;margin-top:6px"><label style="margin:0"><input id="ar" type="checkbox"> Авто-вращение</label>
<button class="s" style="width:auto;margin:0;padding:4px 9px" onclick="resetCam()">В центр (0,0,0)</button></div></div>
<div class="c" id="selbox" style="display:none;border-color:#2563eb;background:#eff6ff">
<label style="color:#1d4ed8">Выбранный узел 4D:</label><div id="selinfo" style="font-size:12px"></div>
<button class="g" onclick="flyToSelected()">Подлететь к этому узлу (в центр)</button></div>
<div class="c"><label>Импульс (SpreadActivation):</label><input id="pq" type="text" placeholder="Закон 0, Silero, план...">
<button class="g" onclick="pulse()">Пустить волну активации</button>
<div style="display:flex;gap:6px"><button onclick="sync()">Обновить БД</button><button class="s" onclick="pause()">Пауза/Старт</button></div></div>
<div class="c"><label>4D-Радар (клик — выбрать):</label><div id="rd" style="max-height:130px;overflow-y:auto"></div></div>
<div class="c" style="border-color:#0ea5e9;background:#f0f9ff">
<label style="color:#0369a1">🔮 Плоскость правильных форм (CozoDB 4D):</label>
<div id="sh_stat" style="font-size:12px;font-weight:700;margin-bottom:5px;color:#0f172a">Синхронизация CozoDB...</div>
<div style="display:flex;gap:5px;margin-bottom:4px">
  <button class="s" onclick="shAct({action:'toggle'})">Слой Вкл/Выкл</button>
  <button onclick="shAct({action:'set_mode',mode:'hybrid'})">Обе Базы+Эталон</button>
</div>
<div style="display:flex;gap:5px;margin-bottom:4px">
  <button style="background:#d97706" onclick="shAct({action:'set_slot',node_id:'demo_B',slot:2,value:false})">🔥 Плавление Б2</button>
  <button class="g" onclick="shAct({action:'set_slot',node_id:'demo_B',slot:2,value:true})">✨ УРА — Эталон!</button>
</div>
<div style="display:flex;gap:5px;margin-bottom:4px">
  <button style="background:#0284c7" onclick="shAct({action:'load_tractor'})">🚜 Проект: Трактор «Поляна-М1»</button>
  <button class="g" onclick="shAct({action:'heal_tractor_gear'})">🔧 Закалить шестерню КПП</button>
</div>
<button class="s" onclick="shAct({action:'shift_archetype'})">🧲 Сменить вектор Б (HNSW перетекание)</button>
<div id="sh_list" style="max-height:110px;overflow-y:auto;margin-top:5px"></div>
</div>
<details class="c" open><summary style="font-size:12px;font-weight:700;cursor:pointer">Что даёт 4D-пространство?</summary>
<div style="font-size:11.5px;line-height:1.4;color:#334155;margin-top:5px">
<b>1. Объём (X,Y,Z):</b> при влёте внутрь кластера узлы расходятся, открывая длинные связи.<br>
<b>2. Ось W:</b> слои от Канона (boot_pack) до Штаба Планирования и симбиоза KAN.<br>
<b>3. Полёт к объекту:</b> двойной клик ставит узел в нулевую точку обзора.</div></details>
</div><script src="/ui/world4d.js?v=8"></script></body></html>`
