package neuro_carpet

import (
	"encoding/json"
	"net/http"
	"time"
)

func RegisterCarpetRoutes(mux *http.ServeMux, baseDir string) {
	nw := InitNexusWeave(baseDir)

	go func() {
		ticker := time.NewTicker(15 * time.Minute)
		defer ticker.Stop()
		for range ticker.C {
			_ = nw.RunDreamConsolidation()
		}
	}()

	mux.HandleFunc("GET /api/v3/carpet/status", func(w http.ResponseWriter, r *http.Request) {
		nw.mu.RLock()
		activePts := 0
		for _, p := range nw.Points {
			if p.StreamMask != 0 || p.Hits > 0 {
				activePts++
			}
		}
		out := map[string]any{
			"ok":           true,
			"total_cells":  len(nw.Points),
			"active_nexus": activePts,
			"total_waves":  nw.TotalWaves,
			"total_fires":  nw.TotalFires,
			"dream_cycles": nw.DreamCycles,
			"dopamine":     nw.Dopamine,
			"cortisol":     nw.Cortisol,
			"cozo_trinity": map[string]bool{
				"soil_db":     nw.SoilDB.OK,
				"mycelium_db": nw.MyceliumDB.OK,
				"dream_db":    nw.DreamDB.OK,
			},
			"recent_log": nw.RecentLog,
		}
		nw.mu.RUnlock()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(out)
	})

	mux.HandleFunc("POST /api/v3/carpet/intersect", func(w http.ResponseWriter, r *http.Request) {
		var in struct {
			Label  string  `json:"label"`
			X      float32 `json:"x"`
			Y      float32 `json:"y"`
			Z      float32 `json:"z"`
			W      float32 `json:"w"`
			Mask   uint32  `json:"mask"`
			Energy float32 `json:"energy"`
		}
		_ = json.NewDecoder(r.Body).Decode(&in)
		if in.Mask == 0 {
			in.Mask = StreamERP | StreamVoice4D
		}
		if in.Energy == 0 {
			in.Energy = 1.2
		}
		pt := nw.IntersectStreams(in.Label, in.X, in.Y, in.Z, in.W, in.Mask, in.Energy)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "point": pt})
	})

	mux.HandleFunc("POST /api/v3/carpet/dream", func(w http.ResponseWriter, r *http.Request) {
		saved := nw.RunDreamConsolidation()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "consolidated_points": saved})
	})
}
