package main

import (
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"sync"
	"time"
)

type ModePreset struct {
	Code        string  `json:"code"`
	Name        string  `json:"name"`
	Purpose     string  `json:"purpose"`
	Instruction string  `json:"instruction"`
	Temperature float64 `json:"temperature"`
	RepPenalty  float64 `json:"repeat_penalty"`
	MaxTokens   int     `json:"max_tokens"`
}

type SpaceConfig struct {
	DefaultSpeaker   string                `json:"default_speaker"`
	FreeSystemPrompt string                `json:"free_system_prompt"`
	RoleSystemPrompt string                `json:"role_system_prompt"`
	HistoryWindow    int                   `json:"history_window"`
	SearchHitsLimit  int                   `json:"search_hits_limit"`
	CardMaxRunes     int                   `json:"card_max_runes"`
	Modes            map[string]ModePreset `json:"modes"`
}

var (
	configsDir      = hubPath("configs")
	spaceConfigPath = hubPath("configs", "space_llm.json")
)

var (
	cfgMu    sync.RWMutex
	spaceCfg = defaultSpaceConfig()
	AppTable = defaultSpaceConfig().Modes
)

func defaultSpaceConfig() SpaceConfig {
	return SpaceConfig{
		DefaultSpeaker:   "Основной",
		FreeSystemPrompt: "%s узла Варанаси. Отвечай по-русски свободно, ясно и по делу. Опора из базы и чата ниже — используй её точно.",
		RoleSystemPrompt: "%s узла Варанаси. Отвечай по-русски, кратко и по сути. Опирайся на факты из базы и не выдумывай несуществующих данных.",
		HistoryWindow:    3,
		SearchHitsLimit:  2,
		CardMaxRunes:     320,
		Modes: map[string]ModePreset{
			"dialog": {Code: "dialog", Name: "Свободный диалог", Purpose: "Живой диалог и озвучка", Instruction: " Говори связно.", Temperature: 0.20, RepPenalty: 1.05, MaxTokens: 220},
			"search": {Code: "search", Name: "Точный поиск", Purpose: "Факты из БД", Instruction: " Только факты из опоры.", Temperature: 0.10, RepPenalty: 1.05, MaxTokens: 140},
			"synth":  {Code: "synth", Name: "Инженерный синтез", Purpose: "Решения по доске", Instruction: " Формат: факт, вывод, шаг, проверка.", Temperature: 0.15, RepPenalty: 1.05, MaxTokens: 200},
		},
	}
}

func loadSpaceConfig() SpaceConfig {
	cfgMu.Lock()
	defer cfgMu.Unlock()
	_ = os.MkdirAll(configsDir, 0755)
	raw, err := os.ReadFile(spaceConfigPath)
	if err != nil {
		b, _ := json.MarshalIndent(spaceCfg, "", "  ")
		_ = os.WriteFile(spaceConfigPath, b, 0644)
		AppTable = spaceCfg.Modes
		return spaceCfg
	}
	var parsed SpaceConfig
	if err := json.Unmarshal(raw, &parsed); err == nil && len(parsed.Modes) > 0 {
		spaceCfg = parsed
		AppTable = spaceCfg.Modes
	}
	return spaceCfg
}

func buildEnvReminder() string {
	spaceBoard.mu.RLock()
	cnt := len(spaceBoard.History)
	spaceBoard.mu.RUnlock()
	return fmt.Sprintf("[Напоминание среды: Узел Варанаси, свободно ОЗУ %d МБ, на доске %d/10 тезисов, ты внутри 100%% Go-пространства (:8200).]", getFreeMemMB(), cnt)
}

func recentBoardContext(limit int) string {
	if limit <= 0 { return "" }
	spaceBoard.mu.RLock()
	defer spaceBoard.mu.RUnlock()
	n := len(spaceBoard.History)
	if n == 0 { return "" }
	start := 0
	if n > limit { start = n - limit }
	var lines []string
	for _, th := range spaceBoard.History[start:] {
		txt := strings.TrimSpace(th.RawText)
		if txt == "" { continue }
		r := []rune(txt)
		if len(r) > 160 { txt = string(r[:160]) + "…" }
		lines = append(lines, fmt.Sprintf("- %s (%s): %s", th.SpeakerID, th.Timestamp, txt))
	}
	if len(lines) == 0 { return "" }
	return "[Последние реплики в чате:\n" + strings.Join(lines, "\n") + "]"
}

func cleanReply(s string) string {
	var b strings.Builder
	for _, r := range s {
		if (r >= 0x3040 && r <= 0x30FF) || (r >= 0x3400 && r <= 0x4DBF) || (r >= 0x4E00 && r <= 0x9FFF) || (r >= 0xAC00 && r <= 0xD7AF) || (r >= 0xF900 && r <= 0xFAFF) { continue }
		b.WriteRune(r)
	}
	return strings.Join(strings.Fields(b.String()), " ")
}

func fallbackDBSearch(prompt string, limit int, maxRunes int) []string {
	var words []string
	for _, w := range strings.Fields(strings.ToLower(prompt)) {
		w = strings.Trim(w, ".,?!:;()[]\"{}")
		if len([]rune(w)) >= 4 { words = append(words, w) }
	}
	if len(words) == 0 { return nil }
	var parts []string
	for _, tbl := range []string{"boot_pack", "thought_node", "potok_knowledge", "wisdom_library"} {
		for _, rec := range dbGetTable("amber/society", tbl) {
			t, _ := rec["title"].(string)
			txt, _ := rec["text"].(string)
			if txt == "" { txt, _ = rec["thesis"].(string) }
			if txt == "" { txt, _ = rec["summary"].(string) }
			if txt == "" || strings.Contains(txt, "<nil>") { continue }
			low := strings.ToLower(t + " " + txt)
			hit := false
			for _, w := range words { if strings.Contains(low, w) { hit = true; break } }
			if hit {
				r := []rune(txt)
				if len(r) > maxRunes { txt = string(r[:maxRunes]) + "…" }
				parts = append(parts, t+": "+txt)
				if len(parts) >= limit { return parts }
			}
		}
	}
	return parts
}

func knowledgeCard(prompt string, hitsLimit int, maxRunes int) string {
	if strings.TrimSpace(prompt) == "" { return "" }
	var parts []string
	if tolmachGo.ready {
		for _, h := range coreDB.SemanticSearch(prompt, hitsLimit) {
			t, _ := h["title"].(string)
			txt, _ := h["text"].(string)
			if txt == "" || strings.Contains(txt, "<nil>") { continue }
			r := []rune(txt)
			if len(r) > maxRunes { txt = string(r[:maxRunes]) + "…" }
			parts = append(parts, t+": "+txt)
		}
	}
	if len(parts) == 0 {
		parts = fallbackDBSearch(prompt, hitsLimit, maxRunes)
	}
	if len(parts) == 0 { return "" }
	return "[Опора из живой базы: " + strings.Join(parts, " | ") + "]"
}

func safeConfigName(name string) (string, bool) {
	base := filepath.Base(strings.TrimSpace(name))
	if base == "" || base == "." || !strings.HasSuffix(base, ".json") { return "", false }
	return filepath.Join(configsDir, base), true
}

func registerPresetsTable(mux *http.ServeMux) {
	loadSpaceConfig()
	mux.HandleFunc("GET /api/space/table", func(w http.ResponseWriter, r *http.Request) {
		cfg := loadSpaceConfig()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "presets": cfg.Modes, "env_reminder": buildEnvReminder(), "config": cfg})
	})
	mux.HandleFunc("GET /api/configs/list", func(w http.ResponseWriter, r *http.Request) {
		loadSpaceConfig()
		entries, _ := os.ReadDir(configsDir)
		var files []string
		for _, e := range entries {
			if !e.IsDir() && strings.HasSuffix(e.Name(), ".json") { files = append(files, e.Name()) }
		}
		sort.Strings(files)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "dir": configsDir, "files": files})
	})
	mux.HandleFunc("GET /api/configs/file", func(w http.ResponseWriter, r *http.Request) {
		p, ok := safeConfigName(r.URL.Query().Get("name"))
		if !ok { http.Error(w, "invalid config name", 400); return }
		raw, err := os.ReadFile(p)
		if err != nil { http.Error(w, err.Error(), 404); return }
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "name": filepath.Base(p), "content": string(raw)})
	})
	mux.HandleFunc("POST /api/configs/file", func(w http.ResponseWriter, r *http.Request) {
		var in struct{ Name, Content string }
		if err := json.NewDecoder(r.Body).Decode(&in); err != nil { http.Error(w, "bad json", 400); return }
		p, ok := safeConfigName(in.Name)
		if !ok { http.Error(w, "invalid config name", 400); return }
		var check any
		if err := json.Unmarshal([]byte(in.Content), &check); err != nil { http.Error(w, "JSON syntax error: "+err.Error(), 400); return }
		pretty, _ := json.MarshalIndent(check, "", "  ")
		if err := os.WriteFile(p, pretty, 0644); err != nil { http.Error(w, err.Error(), 500); return }
		loadSpaceConfig()
		recordObserve("config", "INFO", "Сохранена внешняя настройка: "+filepath.Base(p), 0)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "name": filepath.Base(p), "content": string(pretty)})
	})
	mux.HandleFunc("POST /api/space/ask", func(w http.ResponseWriter, r *http.Request) {
		cfg := loadSpaceConfig()
		var in struct{ Mode, Speaker, Prompt string }
		_ = json.NewDecoder(r.Body).Decode(&in)
		if strings.TrimSpace(in.Speaker) == "" { in.Speaker = cfg.DefaultSpeaker }
		sp := getSpeakerSpec(in.Speaker)
		if in.Mode == "" { in.Mode = sp.Mode }
		pr, ok := cfg.Modes[in.Mode]
		if !ok { pr = cfg.Modes["dialog"] }
		card := knowledgeCard(in.Prompt, cfg.SearchHitsLimit, cfg.CardMaxRunes)
		opBrief := buildOperativeBrief(in.Prompt)
		
		kanSenseAndGuide(in.Speaker, in.Prompt, "4d_ask")
		coord4d, kan4dCtx := buildKan4DContext(in.Speaker, in.Prompt)
		hist := recentBoardContext(cfg.HistoryWindow)
		sysTpl := cfg.RoleSystemPrompt
		if sp.Code == "main" { sysTpl = cfg.FreeSystemPrompt }
		sysP := fmt.Sprintf(sysTpl, sp.Title) + pr.Instruction
		var userBlocks []string
		if card != "" { userBlocks = append(userBlocks, card) }
		if opBrief != "" { userBlocks = append(userBlocks, opBrief) }
		if hist != "" { userBlocks = append(userBlocks, hist) }
		if loadVector4DCfg().Pass4DToLLM && kan4dCtx != "" { userBlocks = append(userBlocks, kan4dCtx) }
		userBlocks = append(userBlocks, "Вопрос: "+in.Prompt)
		usrP := strings.Join(userBlocks, "\n\n")
		maxTok := pr.MaxTokens
		if maxTok <= 0 { maxTok = 180 }
		temp := pr.Temperature
		if temp <= 0 { temp = 0.15 }
		repPen := pr.RepPenalty
		if repPen <= 0 { repPen = 1.05 }
		t0 := time.Now()
		rep := cleanReply(askEngine(18091, "lfm2.5-1.2b-v2", sysP, usrP, maxTok, temp, repPen))
		ms := time.Since(t0).Milliseconds()
		recordObserve("llm", "INFO", fmt.Sprintf("%s [%s/%s]: %s", in.Speaker, sp.Code, pr.Code, in.Prompt), ms)
		spaceBoard.Bus <- DigitalThought{SpeakerID: "Пользователь", TargetID: in.Speaker, RawText: in.Prompt, KeyConcepts: []string{pr.Name}, VoiceDirect: "input", Timestamp: time.Now().Format("15:04:05")}
		spaceBoard.Bus <- DigitalThought{SpeakerID: in.Speaker, TargetID: "all", RawText: rep, KeyConcepts: []string{pr.Name}, VoiceDirect: "live", Timestamp: time.Now().Format("15:04:05")}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "mode": pr.Code, "role_code": sp.Code, "speaker": in.Speaker, "reply": rep, "latency_ms": ms, "reminder": buildEnvReminder(), "card": card, "coord_4d": coord4d, "kan_4d": kan4dCtx})
	})
}
