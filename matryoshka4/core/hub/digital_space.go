package main

import (
	"encoding/json"; "net/http"; "sync"; "time"
)

type DigitalThought struct {
	SpeakerID    string             `json:"speaker_id"`
	TargetID     string             `json:"target_id"`
	RawText      string             `json:"raw_text"`
	IntentVector map[string]float32 `json:"intent_vector"`
	KeyConcepts  []string           `json:"key_concepts"`
	VoiceDirect  string             `json:"voice_direct"`
	Timestamp    string             `json:"timestamp"`
}

type SharedBoard struct {
	mu          sync.RWMutex
	ChosenNames map[string]string `json:"chosen_names"`
	KeyConcepts []string          `json:"key_concepts"`
	History     []DigitalThought  `json:"history"`
	Bus         chan DigitalThought `json:"-"`
}

var spaceBoard = &SharedBoard{
	ChosenNames: map[string]string{
		"brain":   "Архитектор",
		"router":  "Летописец",
		"extract": "Искатель",
	},
	KeyConcepts: []string{"Узел Варанаси", "Единое Go-пространство", "SurrealDB amber/society"},
	Bus:         make(chan DigitalThought, 64),
}

func startDigitalSpace(mux *http.ServeMux) {
	go func() {
		for th := range spaceBoard.Bus {
			spaceBoard.mu.Lock()
			if len(spaceBoard.History) >= 10 { spaceBoard.History = spaceBoard.History[len(spaceBoard.History)-9:] }
			spaceBoard.History = append(spaceBoard.History, th)
			for _, k := range th.KeyConcepts {
				if k != "" { spaceBoard.KeyConcepts = append(spaceBoard.KeyConcepts, k) }
			}
			if len(spaceBoard.KeyConcepts) > 12 { spaceBoard.KeyConcepts = spaceBoard.KeyConcepts[len(spaceBoard.KeyConcepts)-12:] }
			spaceBoard.mu.Unlock()
		}
	}()

	mux.HandleFunc("GET /api/space/board", func(w http.ResponseWriter, r *http.Request) {
		spaceBoard.mu.RLock()
		defer spaceBoard.mu.RUnlock()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{
			"ok":           true,
			"chosen_names": spaceBoard.ChosenNames,
			"key_concepts": spaceBoard.KeyConcepts,
			"history":      spaceBoard.History,
		})
	})

	mux.HandleFunc("POST /api/space/thought", func(w http.ResponseWriter, r *http.Request) {
		var th DigitalThought
		if err := json.NewDecoder(r.Body).Decode(&th); err != nil {
			http.Error(w, "bad json", 400); return
		}
		if th.Timestamp == "" { th.Timestamp = time.Now().Format("15:04:05") }
		if th.VoiceDirect == "" { th.VoiceDirect = "live" }
		spaceBoard.Bus <- th
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "queued": th})
	})
}
