package main

import (
	"encoding/json"; "fmt"; "net/http"; "strings"; "sync"
)

type RoleSpec struct {
	Code   string `json:"code"`
	Title  string `json:"title"`
	Mode   string `json:"mode"`
	Desc   string `json:"desc"`
	Skills string `json:"skills"`
}

var (
	roleMu      sync.RWMutex
	activeRoles = map[string]string{"Архитектор": "main", "Летописец": "main", "Искатель": "main"}
	cachedSpecs = map[string]RoleSpec{
		"main": {Code: "main", Title: "Основной (Свободная личность)", Mode: "dialog", Desc: "Роли отключены. Свободное творчество и живое общение без рамок.", Skills: "Открытое мышление и свободный диалог"},
	}
)

func syncRolesFromDB() {
	recs := dbGetTable("amber/society", "role_specializations")
	roleMu.Lock()
	for _, r := range recs {
		code, _ := r["code"].(string)
		title, _ := r["title"].(string)
		mode, _ := r["mode"].(string)
		desc, _ := r["desc"].(string)
		skills, _ := r["skills"].(string)
		if code != "" { cachedSpecs[code] = RoleSpec{Code: code, Title: title, Mode: mode, Desc: desc, Skills: skills} }
	}
	roleMu.Unlock()
}

func getSpeakerSpec(speaker string) RoleSpec {
	syncRolesFromDB()
	roleMu.RLock()
	code := activeRoles[speaker]
	if code == "" { code = "main" }
	sp, ok := cachedSpecs[code]
	roleMu.RUnlock()
	if !ok { return cachedSpecs["main"] }
	return sp
}

func registerFreedomRoles(mux *http.ServeMux) {
	syncRolesFromDB()
	mux.HandleFunc("GET /api/roles/state", func(w http.ResponseWriter, r *http.Request) {
		syncRolesFromDB()
		roleMu.RLock()
		defer roleMu.RUnlock()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "active": activeRoles, "specs": cachedSpecs})
	})

	mux.HandleFunc("POST /api/roles/switch", func(w http.ResponseWriter, r *http.Request) {
		var in struct{ Speaker, Role string }
		_ = json.NewDecoder(r.Body).Decode(&in)
		if in.Speaker == "" { in.Speaker = "Архитектор" }
		if in.Role == "" { in.Role = "main" }
		roleMu.Lock()
		activeRoles[in.Speaker] = in.Role
		roleMu.Unlock()
		sp := getSpeakerSpec(in.Speaker)
		recordObserve("roles", "INFO", fmt.Sprintf("%s -> %s (%s)", in.Speaker, sp.Title, sp.Code), 0)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "speaker": in.Speaker, "spec": sp})
	})

	mux.HandleFunc("POST /api/roles/create", func(w http.ResponseWriter, r *http.Request) {
		var in RoleSpec
		_ = json.NewDecoder(r.Body).Decode(&in)
		in.Code = strings.TrimSpace(strings.ToLower(in.Code))
		if in.Code == "" || in.Title == "" { http.Error(w, "code and title required", 400); return }
		if in.Mode == "" { in.Mode = "synth" }
		dbUpsertNS("amber/society", "role_specializations", in.Code, map[string]any{"code": in.Code, "title": in.Title, "mode": in.Mode, "desc": in.Desc, "skills": in.Skills})
		syncRolesFromDB()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "created": in})
	})
}
