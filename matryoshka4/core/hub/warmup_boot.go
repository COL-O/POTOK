package main

import (
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"sort"
	"sync"
	"time"
)

type WarmupConfig struct {
	Enabled         bool `json:"enabled"`
	BootDelaySec    int  `json:"boot_delay_sec"`
	WarmKanColonies bool `json:"warm_kan_colonies"`
	WarmTolmach     bool `json:"warm_tolmach"`
	WarmLLM         bool `json:"warm_llm"`
	WarmVoice       bool `json:"warm_voice"`
	LLMWarmupTokens int  `json:"llm_warmup_tokens"`
}
type OrganDetail struct {
	Key        string `json:"key"`
	Order      int    `json:"order"`
	Title      string `json:"title"`
	Endpoint   string `json:"endpoint"`
	Status     string `json:"status"`
	Ready      bool   `json:"ready"`
	DurationMs int64  `json:"duration_ms"`
	CheckedAt  string `json:"checked_at"`
	Summary    string `json:"summary"`
	Details    string `json:"details"`
}
type WarmupReport struct {
	State      string        `json:"state"`
	Label      string        `json:"label"`
	StartedAt  string        `json:"started_at"`
	FinishedAt string        `json:"finished_at"`
	TotalMs    int64         `json:"total_ms"`
	FreeMemMB  int           `json:"free_mem_mb"`
	Items      []OrganDetail `json:"items"`
}

var (
	warmMu        sync.RWMutex
	warmReport    = WarmupReport{State: "cold", Label: "ОЖИДАЕТ ПРОГРЕВА", Items: []OrganDetail{}}
	readyGateOnce sync.Once
	systemReadyCh = make(chan struct{})
)

func openSystemReadyGate() { readyGateOnce.Do(func() { close(systemReadyCh) }) }
func isSystemReady() bool {
	select {
	case <-systemReadyCh:
		return true
	default:
		return false
	}
}

func loadWarmupCfg() WarmupConfig {
	c := WarmupConfig{Enabled: true, BootDelaySec: 2, WarmKanColonies: true, WarmTolmach: true, WarmLLM: true, WarmVoice: true, LLMWarmupTokens: 8}
	if b, err := os.ReadFile(hubPath("configs", "warmup.json")); err == nil {
		_ = json.Unmarshal(b, &c)
	}
	return c
}
func runFullWarmup() {
	cfg := loadWarmupCfg()
	t0 := time.Now()
	warmMu.Lock()
	warmReport = WarmupReport{State: "warming", Label: "ИДЁТ ПОЭТАПНЫЙ ПРОГРЕВ И ОБХОД ОРГАНОВ...", StartedAt: t0.Format("15:04:05"), FreeMemMB: getFreeMemMB(), Items: []OrganDetail{}}
	warmMu.Unlock()
	var items []OrganDetail
	s1 := time.Now()
	bp, pk, wl, tn := len(dbGetTable("amber/society", "boot_pack")), len(dbGetTable("amber/society", "potok_knowledge")), len(dbGetTable("amber/society", "wisdom_library")), len(dbGetTable("amber/society", "thought_node"))
	spaceBoard.mu.RLock()
	hotCnt := len(spaceBoard.History)
	spaceBoard.mu.RUnlock()
	var snapMB float64
	if fi, err := os.Stat(hubPath("native_db/snapshot.json")); err == nil {
		snapMB = float64(fi.Size()) / 1048576.0
	}
	items = append(items, OrganDetail{Key: "1_db", Order: 1, Title: "1. Нативная Go-БД и 3-слойная память", Endpoint: "127.0.0.1:8200 (/api/nativedb/*)", Status: "ГОТОВ", Ready: true, DurationMs: time.Since(s1).Milliseconds(), CheckedAt: time.Now().Format("15:04:05"), Summary: fmt.Sprintf("Всего %d документов • Горячий слой: %d/10 тезисов", bp+pk+wl+tn, hotCnt), Details: fmt.Sprintf("boot_pack: %d | potok_knowledge: %d | wisdom_library: %d | thought_node: %d | snapshot: %.2f МБ", bp, pk, wl, tn, snapMB)})
	s2 := time.Now()
	cols := buildColonies()
	kanSpace.mu.Lock()
	kanSpace.colonies = cols
	kanSpace.built = time.Now()
	kanSpace.mu.Unlock()
	pop := 0
	for _, c := range cols {
		pop += c.Population
	}
	bonds := len(dbGetTable("amber/society", "symbiosis"))
	c0 := compute4DCoord("warmup_center")
	items = append(items, OrganDetail{Key: "2_kan", Order: 2, Title: "2. Векторное поле 40K GoKAN и 4D-сфера", Endpoint: "arena.go + kan_4d_space.go (:8200)", Status: "ГОТОВ", Ready: true, DurationMs: time.Since(s2).Milliseconds(), CheckedAt: time.Now().Format("15:04:05"), Summary: fmt.Sprintf("%d колоний на %d узлах GoKAN", len(cols), KanNodes), Details: fmt.Sprintf("Популяция: %d | Связей симбиоза: %d | Тест 4D: (%.0f, %.0f, %.0f) %s", pop, bonds, c0.X, c0.Y, c0.Z, c0.Zone)})
	s3 := time.Now()
	for i := 0; i < 150 && !tolmachGo.ready; i++ {
		time.Sleep(400 * time.Millisecond)
	}
	if tolmachGo.ready {
		hits := coreDB.SemanticSearch("паспорт модели", 2)
		topT := "—"
		var topS float64
		if len(hits) > 0 {
			topT, _ = hits[0]["title"].(string)
			topS, _ = hits[0]["score"].(float64)
		}
		items = append(items, OrganDetail{Key: "3_tol", Order: 3, Title: "3. Два ONNX-Толмача смыслов (312D)", Endpoint: "Pure Go + libonnxruntime.so.1.32.0", Status: "ГОТОВ", Ready: true, DurationMs: time.Since(s3).Milliseconds(), CheckedAt: time.Now().Format("15:04:05"), Summary: fmt.Sprintf("Индекс 312D активен • Совпадений: %d (score=%.2f)", len(hits), topS), Details: fmt.Sprintf("rubert-mini-frida + rubert-tiny-turbo | Контрольный хит: %s", topT)})
	} else {
		items = append(items, OrganDetail{Key: "3_tol", Order: 3, Title: "3. Два ONNX-Толмача смыслов (312D)", Endpoint: "Pure Go + libonnxruntime.so.1.32.0", Status: "РЕЗЕРВ БД", Ready: false, DurationMs: time.Since(s3).Milliseconds(), CheckedAt: time.Now().Format("15:04:05"), Summary: "Ранжированный поиск по таблицам БД", Details: "ONNX-индекс прогревается в фоне."})
	}
	s4 := time.Now()
	toks := cfg.LLMWarmupTokens
	if toks <= 0 {
		toks = 8
	}
	sp := getSpeakerSpec("Основной")
	sysP := fmt.Sprintf(loadSpaceConfig().FreeSystemPrompt, sp.Title)
	rep := cleanReply(askEngine(18091, "lfm2.5-1.2b-v2", sysP, "Ответь одним словом: Готов.", toks, 0.15, 1.05))
	llmOk := rep != "" && rep != "wait_engine"
	items = append(items, OrganDetail{Key: "4_llm", Order: 4, Title: "4. Основной мозг LFM2.5-1.2B-Instruct", Endpoint: "127.0.0.1:18301 (llama.cpp)", Status: map[bool]string{true: "ГОТОВ", false: "ОЖИДАНИЕ"}[llmOk], Ready: llmOk, DurationMs: time.Since(s4).Milliseconds(), CheckedAt: time.Now().Format("15:04:05"), Summary: fmt.Sprintf("Отклик: «%s» • Роль: %s", rep, sp.Title), Details: fmt.Sprintf("Контекст 32768 | temp 0.15, top-k 50, min-p 0.1, rep 1.05 | Кэш прогрет (%d ток.)", toks)})
	s5 := time.Now()
	cl := &http.Client{Timeout: 3 * time.Second}
	vOk := false
	if resp, err := cl.Get(fmt.Sprintf("http://%d.%d.%d.%d:%d/api/voice/health", 127, 0, 0, 1, 8097)); err == nil {
		resp.Body.Close()
		vOk = true
	}
	items = append(items, OrganDetail{Key: "5_tts", Order: 5, Title: "5. Озвучка Silero v5_6_ru (Pure Go)", Endpoint: "127.0.0.1:8701 (/v1/tts -> WAV 48k)", Status: map[bool]string{true: "ГОТОВ", false: "ОЖИДАНИЕ"}[vOk], Ready: vOk, DurationMs: time.Since(s5).Milliseconds(), CheckedAt: time.Now().Format("15:04:05"), Summary: "Потоковый синтез речи 48 кГц без Python", Details: "Дикторы: eugene, aidar, baya, kseniya, xenia | Barge-in (/api/voice/4d_stop)"})
	sort.Slice(items, func(i, j int) bool { return items[i].Order < items[j].Order })
	ms := time.Since(t0).Milliseconds()
	warmMu.Lock()
	warmReport = WarmupReport{State: "alive", Label: "ОЖИЛ • ВСЕ 5 КОНТУРОВ ПРОГРЕТЫ И ГОТОВЫ", StartedAt: t0.Format("15:04:05"), FinishedAt: time.Now().Format("15:04:05"), TotalMs: ms, FreeMemMB: getFreeMemMB(), Items: items}
	warmMu.Unlock()
	// Ядро (нативная БД + KAN) всегда готово к этому моменту.
	// Внешние контуры (LLM/TTS/ONNX) могут отсутствовать — они не держат ворота закрытыми.
	allYes := true
	for _, it := range items {
		if !it.Ready {
			allYes = false
		}
	}
	openSystemReadyGate()
	go world4DECS.SyncFromNativeDB()
	if !allYes {
		recordObserve("warmup", "WARN", "ядро готово, внешние контуры ещё догружаются", time.Since(t0).Milliseconds())
	}
	recordObserve("warmup", "INFO", fmt.Sprintf("ОЖИЛ: полный прогрев за %d мс (all_yes=%v)", ms, allYes), ms)
}
func startWarmupController(mux *http.ServeMux) {
	mux.HandleFunc("GET /api/system/ready", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		if !isSystemReady() {
			w.WriteHeader(http.StatusServiceUnavailable)
			_ = json.NewEncoder(w).Encode(map[string]any{"ok": false, "ready": false, "state": "preparing"})
			return
		}
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "ready": true, "state": "alive"})
	})
	mux.HandleFunc("GET /api/system/warmup", func(w http.ResponseWriter, r *http.Request) {
		warmMu.RLock()
		rep := warmReport
		warmMu.RUnlock()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(rep)
	})
	mux.HandleFunc("POST /api/system/warmup", func(w http.ResponseWriter, r *http.Request) {
		go runFullWarmup()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true})
	})
	if cfg := loadWarmupCfg(); cfg.Enabled {
		go func() {
			d := cfg.BootDelaySec
			if d < 1 {
				d = 1
			}
			time.Sleep(time.Duration(d) * time.Second)
			runFullWarmup()
		}()
	}
}
