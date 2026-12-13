package main

// harmony_symbiosis.go — органы «Созвучие» и «Колонии KAN».
//
// Созвучие: текст проверяется толмачами (312D) на соответствие карточкам базы.
// Вердикт: созвучно / частично / инородно. Инородный текст гармонизируется —
// получает ближайшую опору из базы. Silero может озвучить вердикт.
//
// Колонии: 40 000 KAN распределяются по объектам пространства (документы,
// программы, модели, роли, задачи). Каждая колония растёт делением до предела,
// пока не заполнит объект собой. Связка «объект ↔ колония ↔ толмач ↔ роль»
// хранится в таблице symbiosis — это и есть слияние в единый организм.

import (
	"bytes"
	"encoding/json"
	"fmt"
	"net/http"
	"sort"
	"strings"
	"os"; "sync"
	"time"
)

// ---------------- Орган созвучия ----------------

type HarmonyState struct {
	mu           sync.RWMutex
	Checks       int
	SumResonance float64
	Harmonized   int
	LastVerdict  string
	LastObject   string
	LastScore    float64
}

var harmony = &HarmonyState{}

func harmonyVerdict(score float64) string {
	switch {
	case score >= loadKanSymbiosisCfg().HarmonyHigh:
		return "созвучно"
	case score >= loadKanSymbiosisCfg().HarmonyMid:
		return "частично"
	default:
		return "инородно"
	}
}

func harmonyScore(text string) (float64, []map[string]any) {
	raw := coreDB.SemanticSearch(text, loadKanSymbiosisCfg().SearchCandidates)
	best := 0.0
	clean := make([]map[string]any, 0, len(raw))
	for _, h := range raw {
		txt, _ := h["text"].(string)
		if strings.Contains(txt, "<nil>") || strings.TrimSpace(txt) == "" {
			continue
		}
		clean = append(clean, h)
		if s, ok := h["score"].(float64); ok && s > best {
			best = s
		}
	}
	return best, clean
}

func registerHarmony(mux *http.ServeMux) {
	mux.HandleFunc("POST /api/harmony/check", func(w http.ResponseWriter, r *http.Request) {
		var in struct {
			Text    string `json:"text"`
			Speaker string `json:"speaker"`
		}
		_ = json.NewDecoder(r.Body).Decode(&in)
		in.Text = strings.TrimSpace(in.Text)
		if in.Text == "" {
			http.Error(w, "text required", 400)
			return
		}
		t0 := time.Now()
		score, hits := harmonyScore(in.Text)
		verdict := harmonyVerdict(score)
		opora := ""
		if len(hits) > 0 {
			t, _ := hits[0]["title"].(string)
			txt, _ := hits[0]["text"].(string)
			if len([]rune(txt)) > 180 {
				txt = string([]rune(txt)[:180]) + "…"
			}
			opora = strings.TrimSpace(t + ": " + txt)
		}
		harmonized := ""
		if verdict == "инородно" && opora != "" {
			harmonized = "Ближайшая опора пространства: " + opora
		}
		ms := time.Since(t0).Milliseconds()

		harmony.mu.Lock()
		harmony.Checks++
		harmony.SumResonance += score
		if harmonized != "" {
			harmony.Harmonized++
		}
		harmony.LastVerdict = verdict
		harmony.LastObject = in.Text
		harmony.LastScore = score
		harmony.mu.Unlock()

		recordObserve("harmony", "INFO", fmt.Sprintf("созвучие [%s]: %.3f (%s) %d мс", in.Speaker, score, verdict, ms), ms)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{
			"ok": true, "text": in.Text, "resonance": score, "verdict": verdict,
			"opora": opora, "harmonized": harmonized, "top": hits, "latency_ms": ms,
		})
	})

	mux.HandleFunc("GET /api/harmony/state", func(w http.ResponseWriter, r *http.Request) {
		harmony.mu.RLock()
		n, sum, harm, v, obj, sc := harmony.Checks, harmony.SumResonance, harmony.Harmonized, harmony.LastVerdict, harmony.LastObject, harmony.LastScore
		harmony.mu.RUnlock()
		avg := 0.0
		if n > 0 {
			avg = sum / float64(n)
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{
			"ok": true, "organ": "Созвучие (толмачи 312D + Silero)",
			"checks": n, "avg_resonance": avg, "harmonized": harm,
			"last_verdict": v, "last_text": obj, "last_score": sc,
			"scale": "0.78+ созвучно • 0.55+ частично • ниже инородно",
		})
	})

	// Silero озвучивает вердикт — орган говорит, что он слышит в пространстве.
	mux.HandleFunc("POST /api/harmony/speak", func(w http.ResponseWriter, r *http.Request) {
		var in struct {
			Text string `json:"text"`
		}
		_ = json.NewDecoder(r.Body).Decode(&in)
		in.Text = strings.TrimSpace(in.Text)
		if in.Text == "" {
			http.Error(w, "text required", 400)
			return
		}
		score, _ := harmonyScore(in.Text)
		verdict := harmonyVerdict(score)
		phrase := fmt.Sprintf("Созвучие %.2f. %s.", score, verdict)
		pl, _ := json.Marshal(map[string]any{"text": phrase, "speaker": "eugene"})
		go func() {
			cl := &http.Client{Timeout: 90 * time.Second, Transport: &http.Transport{Proxy: nil}}
			resp, err := cl.Post("http://127.0.0.1:8701/v1/play", "application/json", bytes.NewReader(pl))
			if err == nil {
				_ = resp.Body.Close()
			}
		}()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "phrase": phrase, "resonance": score, "verdict": verdict})
	})
}

// ---------------- Колонии KAN ----------------

type KanColony struct {
	ID         string  `json:"id"`
	Object     string  `json:"object"`
	Table      string  `json:"table"`
	Start      int     `json:"start"`
	Size       int     `json:"size"`
	Population int     `json:"population"`
	Density    float64 `json:"density"`
	Born       int64   `json:"born"`
}

type colonySpace struct {
	mu       sync.RWMutex
	colonies []KanColony
	built    time.Time
}

var kanSpace = &colonySpace{}

var colonyTables = []struct{ NS, Table string }{
	{"amber/society", "boot_pack"},
	{"amber/society", "potok_knowledge"},
	{"amber/society", "wisdom_library"},
	{"amber/society", "thought_node"},
	{"amber/society", "model_notebooks"},
	{"amber/society", "role_specializations"},
	{"amber/society", "plan_task"},
	{"amber/society", "plan_directive"},
	{"planning/core", "plan_methods"},
	{"planning/core", "plan_roles"},
	// База №2 — инженерная поляна: колонии растут и здесь, чтобы 40K GoKAN
	// покрывали оба пространства, а не только amber/society.
	{"polyana_2/base", "boot_pack"},
	{"polyana_2/base", "potok_knowledge"},
	{"polyana_2/base", "wisdom_library"},
	{"polyana_2/base", "thought_node"},
	{"polyana_2/base", "plan_task"},
	{"polyana_2/base", "cad_products"},
	{"polyana_2/base", "firmware"},
	{"polyana_2/base", "drakon_schemes"},
	{"polyana_2/base", "geo"},
	{"polyana_2/base", "knowledge"},
}

// buildColonies делит 40 000 KAN между объектами пространства.
// Доля пропорциональна числу объектов таблицы: каждый объект получает
// свою колонию, которая затем растёт делением (breed) до размера.
func buildColonies() []KanColony {
	type obj struct{ Table, ID, Title string }
	var objs []obj
	for _, tb := range colonyTables {
		for _, rec := range dbGetTable(tb.NS, tb.Table) {
			id, _ := rec["id"].(string)
			if id == "" {
				id, _ = rec["code"].(string)
			}
			// applyUpsertMem хранит id как "таблица:ключ" — снимаем префикс,
			// иначе получается двойной "boot_pack:boot_pack:x".
			if i := strings.Index(id, ":"); i >= 0 && i < len(id)-1 {
				id = id[i+1:]
			}
			if id == "" {
				continue
			}
			title, _ := rec["title"].(string)
			if title == "" {
				title, _ = rec["name"].(string)
			}
			objs = append(objs, obj{tb.Table, id, title})
		}
	}
	sort.Slice(objs, func(i, j int) bool {
		if objs[i].Table != objs[j].Table {
			return objs[i].Table < objs[j].Table
		}
		return objs[i].ID < objs[j].ID
	})
	if len(objs) == 0 {
		return nil
	}
	per := KanNodes / len(objs)
	if per < 8 {
		per = 8
	}
	now := time.Now().Unix()
	out := make([]KanColony, 0, len(objs))
	pos := 0
	for i, o := range objs {
		size := per
		if i == len(objs)-1 {
			size = KanNodes - pos
		}
		if size < 1 {
			size = 1
		}
		name := o.Title
		if name == "" {
			name = o.ID
		}
		out = append(out, KanColony{
			ID:     o.Table + ":" + o.ID,
			Object: name, Table: o.Table,
			Start: pos, Size: size, Population: 1, Born: now,
		})
		pos += size
		if pos >= KanNodes {
			break
		}
	}
	return out
}


type KanSymbiosisCfg struct {
	AutoColonizeOnBoot bool    `json:"auto_colonize_on_boot"`
	HarmonyHigh        float64 `json:"harmony_high"`
	HarmonyMid         float64 `json:"harmony_mid"`
	SearchCandidates   int     `json:"search_candidates"`
	DefaultTolmach     string  `json:"default_tolmach"`
	ColonyMaxLen       int     `json:"colony_max_len"`
}

func loadKanSymbiosisCfg() KanSymbiosisCfg {
	c := KanSymbiosisCfg{AutoColonizeOnBoot: true, HarmonyHigh: 0.78, HarmonyMid: 0.55, SearchCandidates: 8, DefaultTolmach: "rubert-mini-frida", ColonyMaxLen: 60}
	if b, err := os.ReadFile(hubPath("configs", "kan_symbiosis.json")); err == nil {
		_ = json.Unmarshal(b, &c)
	}
	return c
}

func registerKanColonies(mux *http.ServeMux) {
	if loadKanSymbiosisCfg().AutoColonizeOnBoot {
		go func() { time.Sleep(400 * time.Millisecond); cols := buildColonies(); kanSpace.mu.Lock(); kanSpace.colonies = cols; kanSpace.built = time.Now(); kanSpace.mu.Unlock() }()
	}
	mux.HandleFunc("POST /api/kan/colonize", func(w http.ResponseWriter, r *http.Request) {
		cols := buildColonies()
		kanSpace.mu.Lock()
		kanSpace.colonies = cols
		kanSpace.built = time.Now()
		kanSpace.mu.Unlock()
		// Убираем старые колонии, которых нет в новом составе.
		keep := map[string]bool{}
		for _, c := range cols {
			keep[c.ID] = true
		}
		for _, rec := range dbGetTable("amber/society", "kan_colony") {
			rid, _ := rec["id"].(string)
			if i := strings.Index(rid, ":"); i >= 0 && i < len(rid)-1 {
				rid = rid[i+1:]
			}
			if rid != "" && !keep[rid] {
				dbDeleteNS("amber/society", "kan_colony", rid)
			}
		}
		for _, c := range cols {
			dbUpsertNS("amber/society", "kan_colony", c.ID, map[string]any{
				"id": c.ID, "object": c.Object, "table": c.Table,
				"start": c.Start, "size": c.Size, "population": c.Population,
				"born": c.Born, "title": "Колония KAN: " + c.Object,
			})
		}
		recordObserve("kan", "INFO", fmt.Sprintf("колонизация: %d колоний на %d KAN", len(cols), KanNodes), 0)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "colonies": len(cols), "kan_nodes": KanNodes, "built": kanSpace.built})
	})

	mux.HandleFunc("GET /api/kan/colonies", func(w http.ResponseWriter, r *http.Request) {
		kanSpace.mu.RLock()
		cols := append([]KanColony(nil), kanSpace.colonies...)
		built := kanSpace.built
		kanSpace.mu.RUnlock()
		if len(cols) == 0 {
			cols = buildColonies()
		}
		total := 0
		for _, c := range cols {
			total += c.Population
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{
			"ok": true, "colonies": len(cols), "total_population": total,
			"kan_nodes": KanNodes, "built": built, "list": cols,
		})
	})

	// breed — размножение: колония делится и заполняет объект собой.
	mux.HandleFunc("POST /api/kan/breed", func(w http.ResponseWriter, r *http.Request) {
		var in struct {
			Colony     string `json:"colony"`
			Generations int   `json:"generations"`
		}
		_ = json.NewDecoder(r.Body).Decode(&in)
		if in.Generations <= 0 {
			in.Generations = 1
		}
		if in.Generations > 12 {
			in.Generations = 12
		}
		kanSpace.mu.Lock()
		if len(kanSpace.colonies) == 0 {
			kanSpace.colonies = buildColonies()
		}
		grown := 0
		for i := range kanSpace.colonies {
			c := &kanSpace.colonies[i]
			if in.Colony != "" && c.ID != in.Colony {
				continue
			}
			before := c.Population
			for g := 0; g < in.Generations; g++ {
				c.Population *= 2
				if c.Population > c.Size {
					c.Population = c.Size
				}
			}
			if c.Size > 0 {
				c.Density = float64(c.Population) / float64(c.Size)
			}
			if c.Population != before {
				grown++
				dbUpsertNS("amber/society", "kan_colony", c.ID, map[string]any{
					"id": c.ID, "object": c.Object, "table": c.Table,
					"start": c.Start, "size": c.Size, "population": c.Population,
					"density": c.Density, "born": c.Born, "title": "Колония KAN: " + c.Object,
				})
			}
		}
		kanSpace.mu.Unlock()
		recordObserve("kan", "INFO", fmt.Sprintf("размножение KAN: выросли %d колоний (поколений %d)", grown, in.Generations), 0)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "grown": grown, "generations": in.Generations})
	})
}

// ---------------- Симбиоз ----------------

func registerSymbiosis(mux *http.ServeMux) {
	mux.HandleFunc("POST /api/symbiosis/bind", func(w http.ResponseWriter, r *http.Request) {
		var in struct {
			Object string `json:"object"`
			Colony string `json:"colony"`
			Tolmach string `json:"tolmach"`
			Role   string `json:"role"`
			Kind   string `json:"kind"`
		}
		_ = json.NewDecoder(r.Body).Decode(&in)
		if in.Object == "" {
			http.Error(w, "object required", 400)
			return
		}
		if in.Tolmach == "" {
			in.Tolmach = loadKanSymbiosisCfg().DefaultTolmach
		}
		if in.Kind == "" {
			in.Kind = "объект"
		}
		id := strings.ReplaceAll(strings.ToLower(in.Object), " ", "_")
		if len([]rune(id)) > 60 {
			id = string([]rune(id)[:60])
		}
		rec := map[string]any{
			"id": "symbiosis:" + id, "object": in.Object, "colony": in.Colony,
			"tolmach": in.Tolmach, "role": in.Role, "kind": in.Kind,
			"title": "Симбиоз: " + in.Object, "ts": time.Now().Unix(),
		}
		dbUpsertNS("amber/society", "symbiosis", id, rec)
		recordObserve("symbiosis", "INFO", fmt.Sprintf("слияние: %s ↔ колония %s ↔ %s", in.Object, in.Colony, in.Tolmach), 0)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "record": rec})
	})

	mux.HandleFunc("GET /api/symbiosis/state", func(w http.ResponseWriter, r *http.Request) {
		recs := dbGetTable("amber/society", "symbiosis")
		kanSpace.mu.RLock()
		cols := len(kanSpace.colonies)
		kanSpace.mu.RUnlock()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{
			"ok": true, "organ": "Симбиоз (объект ↔ KAN ↔ толмач ↔ роль)",
			"bonds": len(recs), "colonies": cols, "list": recs,
		})
	})
}
