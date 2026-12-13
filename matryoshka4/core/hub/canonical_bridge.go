package main

import (
	"encoding/json"; "fmt"; "io"; "net/http"; "strings"; "time"
)

func registerCanonicalBridge(mux *http.ServeMux) {
	mux.HandleFunc("POST /api/{org}/{stream}/_json", func(w http.ResponseWriter, r *http.Request) {
		org := r.PathValue("org"); st := r.PathValue("stream")
		if org == "observe" { http.NotFound(w, r); return }
		raw, _ := io.ReadAll(r.Body)
		var batch []map[string]any
		if strings.HasPrefix(strings.TrimSpace(string(raw)), "{") {
			var one map[string]any; if json.Unmarshal(raw, &one) == nil { batch = append(batch, one) }
		} else { _ = json.Unmarshal(raw, &batch) }
		for _, it := range batch {
			lvl := fmt.Sprintf("%v", it["level"]); if lvl == "" || lvl == "<nil>" { lvl = "INFO" }
			recordObserve(st, lvl, fmt.Sprintf("[%s] %v", org, it["message"]), 0)
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"code": 200, "status": []any{map[string]any{"name": st, "successful": len(batch)}}})
	})
	mux.HandleFunc("POST /sql", func(w http.ResponseWriter, r *http.Request) {
		ns := r.Header.Get("NS"); db := r.Header.Get("DB")
		raw, _ := io.ReadAll(r.Body); q := string(raw)
		space := "amber/society"; if strings.Contains(ns+q, "planning") { space = "planning/core" }
		t0 := time.Now(); qLow := strings.ToLower(q)
		var res any
		if strings.HasPrefix(qLow, "relate ") {
			pts := strings.Fields(strings.TrimSuffix(strings.TrimSpace(q), ";"))
			if len(pts) >= 2 {
				chain := strings.Split(pts[1], "->")
				if len(chain) == 3 {
					e := dbRelateNS(space, chain[0], chain[1], chain[2], 1.0)
					res = []any{e}
				}
			}
		} else if strings.Contains(qLow, "info for db") {
			coreDB.mu.RLock(); tbls := map[string]int{}
			for k, v := range coreDB.Spaces[space] { tbls[k] = len(v) }
			res = map[string]any{"engine": "Varanasi Native Go Surreal-Compatible DB", "ns": ns, "db": db, "tables": tbls, "edges": len(coreDB.Edges)}; coreDB.mu.RUnlock()
		} else {
			tbl := "role_specializations"
			for _, c := range []string{"model_notebooks", "thought_node", "plan_directive", "plan_task", "wisdom_library", "boot_pack", "plan_roles", "plan_methods", "observe_events"} {
				if strings.Contains(qLow, c) { tbl = c; break }
			}
			res = dbGetTable(space, tbl)
		}
		us := time.Since(t0).Microseconds(); recordObserve("db", "INFO", fmt.Sprintf("SQL [%s/%s]", ns, db), us/1000)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode([]any{map[string]any{"status": "OK", "time": fmt.Sprintf("%dµs", us), "result": res}})
	})
}
