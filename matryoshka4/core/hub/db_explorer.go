package main

import (
	"encoding/json"; "net/http"; "strings"; "time"
)

func registerDBExplorer(mux *http.ServeMux) {
	mux.HandleFunc("POST /api/db/query", func(w http.ResponseWriter, r *http.Request) {
		var in struct { NS string `json:"ns"`; Query string `json:"query"` }
		_ = json.NewDecoder(r.Body).Decode(&in)
		space := "amber/society"; if strings.Contains(in.NS, "planning") { space = "planning/core" }
		qLow := strings.ToLower(strings.TrimSpace(in.Query)); t0 := time.Now()
		var res any
		if strings.HasPrefix(qLow, "info") {
			coreDB.mu.RLock(); tbls := map[string]int{}
			for k, v := range coreDB.Spaces[space] { tbls[k] = len(v) }
			res = map[string]any{"engine": "Varanasi Native Go DB", "space": space, "tables": tbls, "edges": len(coreDB.Edges)}; coreDB.mu.RUnlock()
		} else {
			tbl := "role_specializations"
			for _, c := range []string{"model_notebooks", "thought_node", "plan_directive", "plan_task", "wisdom_library", "boot_pack", "plan_roles", "plan_methods", "role_specializations"} {
				if strings.Contains(qLow, c) { tbl = c; break }
			}
			res = dbGetTable(space, tbl)
		}
		ms := time.Since(t0).Microseconds(); recordObserve("db", "INFO", "["+space+"] "+in.Query, ms/1000)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode([]any{map[string]any{"status": "OK", "time_us": ms, "result": res}})
	})
}
