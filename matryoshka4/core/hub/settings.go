// settings.go — настройки модулей для Go-варианта окна (:8200).
//
// У основателя окно — Go-бинарь; раньше настройки умела только python-часть
// (Cozo `module_settings`), и карточка «📦 Модули → ④ Настройки» у него
// молча отдавала 404. Здесь — тот же контракт, что hub_server.py:
//
//	GET  /api/settings               — все настройки разом (дефолты + перекрытия);
//	GET  /api/modules/<id>/settings  — настройки одного модуля;
//	PUT  /api/modules/<id>/settings  — сохранить {enabled, params}.
//
// Источники: module_settings_defaults.json (версионируется в git — пороги
// ромашек и прочего), module_settings.json (runtime-перекрытия, в .gitignore).
package main

import (
	"encoding/json"
	"net/http"
	"os"
	"strings"
)

// settingsDoc — {модуль: {enabled, params}}; ключи с "_" (комментарии) пропускаются.
type settingsDoc map[string]struct {
	Enabled bool           `json:"enabled"`
	Params  map[string]any `json:"params"`
}

func loadSettingsDoc(name string) settingsDoc {
	doc := settingsDoc{}
	b, err := os.ReadFile(hubPath(name))
	if err != nil {
		return doc
	}
	// побайтово: ключи "_" (комментарии) и кривые значения не валят весь документ
	var raw map[string]json.RawMessage
	if err := json.Unmarshal(b, &raw); err != nil {
		return settingsDoc{}
	}
	for id, rv := range raw {
		if strings.HasPrefix(id, "_") {
			continue
		}
		var v struct {
			Enabled bool           `json:"enabled"`
			Params  map[string]any `json:"params"`
		}
		if err := json.Unmarshal(rv, &v); err != nil {
			continue
		}
		doc[id] = v
	}
	return doc
}

func saveSettingsDoc(name string, doc settingsDoc) error {
	b, err := json.MarshalIndent(doc, "", " ")
	if err != nil {
		return err
	}
	return os.WriteFile(hubPath(name), b, 0o644)
}

// mergedSettings: дефолты из файла (git), поверх — runtime-перекрытия.
func mergedSettings() settingsDoc {
	out := settingsDoc{}
	for id, v := range loadSettingsDoc("module_settings_defaults.json") {
		if strings.HasPrefix(id, "_") {
			continue
		}
		out[id] = v
	}
	for id, v := range loadSettingsDoc("module_settings.json") {
		out[id] = v
	}
	return out
}

// registerSettings — ручки настроек (контракт python-хаба).
func registerSettings(mux *http.ServeMux) {
	mux.HandleFunc("GET /api/settings", func(w http.ResponseWriter, r *http.Request) {
		writeJSON(w, mergedSettings())
	})

	mux.HandleFunc("GET /api/modules/{id}/settings", func(w http.ResponseWriter, r *http.Request) {
		id := r.PathValue("id")
		if v, ok := mergedSettings()[id]; ok {
			writeJSON(w, v)
			return
		}
		writeJSON(w, map[string]any{"enabled": true, "params": map[string]any{}})
	})

	mux.HandleFunc("PUT /api/modules/{id}/settings", func(w http.ResponseWriter, r *http.Request) {
		id := r.PathValue("id")
		var body struct {
			Enabled *bool          `json:"enabled"`
			Params  map[string]any `json:"params"`
		}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			http.Error(w, "bad settings body", http.StatusBadRequest)
			return
		}
		doc := loadSettingsDoc("module_settings.json")
		cur, ok := doc[id]
		if !ok {
			cur.Enabled = true
			cur.Params = map[string]any{}
		}
		if body.Enabled != nil {
			cur.Enabled = *body.Enabled
		}
		if body.Params != nil {
			cur.Params = body.Params
		}
		doc[id] = cur
		if err := saveSettingsDoc("module_settings.json", doc); err != nil {
			http.Error(w, "save failed: "+err.Error(), http.StatusInternalServerError)
			return
		}
		writeJSON(w, map[string]any{"ok": true, "enabled": cur.Enabled})
	})
}

func writeJSON(w http.ResponseWriter, v any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.Header().Set("Access-Control-Allow-Origin", "*")
	_ = json.NewEncoder(w).Encode(v)
}
