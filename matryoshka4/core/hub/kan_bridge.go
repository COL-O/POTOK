package main

import (
	"encoding/json"; "fmt"; "math"; "net/http"; "strings"; "time"
)

func kanHashVector(text string) []float64 {
	vec := make([]float64, 16)
	for i, r := range []rune(strings.ToLower(text)) {
		idx := (int(r) + i*31) % 16
		vec[idx] += math.Sin(float64(r)*0.07 + float64(i)*0.13)
	}
	return vec
}

func registerKANBridge(mux *http.ServeMux) {
	mux.HandleFunc("GET /api/kan/vector_search", func(w http.ResponseWriter, r *http.Request) {
		q := strings.TrimSpace(r.URL.Query().Get("q")); qLow := strings.ToLower(q); t0 := time.Now()
		vec := kanHashVector(q)
		var hits []map[string]any
		for _, tbl := range []string{"thought_node", "wisdom_library", "boot_pack", "plan_task", "model_notebooks"} {
			for _, rec := range dbGetTable("amber/society", tbl) {
				raw, _ := json.Marshal(rec)
				if qLow == "" || strings.Contains(strings.ToLower(string(raw)), qLow) {
					hits = append(hits, map[string]any{"table": tbl, "record": rec})
					if len(hits) >= 12 { break }
				}
			}
		}
		us := time.Since(t0).Microseconds()
		recordObserve("kan", "INFO", fmt.Sprintf("KAN-40K поиск [%s] -> %d совпадений (%d мкс)", q, len(hits), us), us/1000)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "kan_nodes": KanNodes, "time_us": us, "vector_16d": vec, "total": len(hits), "hits": hits})
	})
}

func kanSenseAndGuide(ns, subject, text string) {
	qLow := strings.ToLower(text)
	if len(qLow) < 4 { return }
	for _, rec := range dbGetTable(ns, "thought_node") {
		id, _ := rec["id"].(string)
		title, _ := rec["title"].(string)
		if id != "" && id != subject && title != "" {
			for _, w := range strings.Fields(qLow) {
				if len([]rune(w)) >= 5 && strings.Contains(strings.ToLower(title), w) {
					recordObserve("kan", "INFO", fmt.Sprintf("KAN-40K подсказка для [%s]: родственный узел -> %s (%s)", subject, id, title), 0)
					return
				}
			}
		}
	}
}
