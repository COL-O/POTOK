package main

import (
	"encoding/json"; "fmt"; "net/http"; "time"
)

func registerPlanStaff(mux *http.ServeMux) {
	mux.HandleFunc("GET /api/plan/board", func(w http.ResponseWriter, r *http.Request) {
		dirs := dbGetTable("amber/society", "plan_directive")
		tasks := dbGetTable("amber/society", "plan_task")
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{
			"ok": true,
			"raw": []any{
				map[string]any{"status": "OK"},
				map[string]any{"result": dirs},
				map[string]any{"result": tasks},
			},
		})
	})

	mux.HandleFunc("POST /api/plan/add", func(w http.ResponseWriter, r *http.Request) {
		var in struct {
			Title string `json:"title"`; RoleCode string `json:"role_code"`; Stage string `json:"stage"`; Kaizen string `json:"kaizen_note"`; StepOrder int `json:"step_order"`
		}
		_ = json.NewDecoder(r.Body).Decode(&in)
		if in.Title == "" { http.Error(w, "title required", 400); return }
		if in.RoleCode == "" { in.RoleCode = "installer" }
		if in.Stage == "" { in.Stage = "В очереди" }
		if in.StepOrder == 0 { in.StepOrder = int(time.Now().Unix() % 100) }
		tid := fmt.Sprintf("t_%d", time.Now().Unix())
		dbUpsertNS("amber/society", "plan_task", tid, map[string]any{
			"title": in.Title, "role_code": in.RoleCode, "stage": in.Stage, "kaizen_note": in.Kaizen, "step_order": in.StepOrder,
		})
		dbRelateNS("amber/society", "role_specializations:"+in.RoleCode, "исполняет", "plan_task:"+tid, 1.0)
		recordObserve("planning", "INFO", "Новая задача в нативной Go-БД: "+in.Title, 0)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "id": "plan_task:" + tid})
	})
}
