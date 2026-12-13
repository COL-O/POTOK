package main

import (
	"encoding/json"; "fmt"; "net/http"; "strings"; "sync"; "sync/atomic"; "time"
)

var (
	v4dMu          sync.RWMutex
	v4dBargeIn     atomic.Bool
	v4dSilenceTill atomic.Int64
	v4dActiveVoice string
	v4dLastEvent   map[string]any
)

func splitSyntagmas(text string) []string {
	r := strings.NewReplacer(",", ",|", ".", ".|", "!", "!|", "?", "?|", "—", "—|")
	var out []string
	for _, s := range strings.Split(r.Replace(text), "|") {
		if t := strings.TrimSpace(s); t != "" { out = append(out, t) }
	}
	return out
}

func resolve4DProsody(speaker string, c Coord4D) (string, string, int64) {
	voice := "aidar"
	switch strings.ToLower(speaker) {
	case "летописец", "chronicler": voice = "baya"
	case "искатель", "seeker": voice = "xenia"
	case "руководитель", "user": voice = "eugene"
	}
	rate := "medium"; if c.Z > 400 { rate = "fast" } else if c.Z < -400 { rate = "slow" }
	return voice, rate, c.T
}

func registerVoiceOrgan4D(mux *http.ServeMux) {
	mux.HandleFunc("POST /api/voice/4d_speak", func(w http.ResponseWriter, r *http.Request) {
		var in struct { Speaker string `json:"speaker"`; Text string `json:"text"` }
		_ = json.NewDecoder(r.Body).Decode(&in)
		if in.Speaker == "" { in.Speaker = "Архитектор" }
		v4dBargeIn.Store(false); c := compute4DCoord(in.Speaker + ":" + in.Text)
		voice, rate, _ := resolve4DProsody(in.Speaker, c); syns := splitSyntagmas(in.Text)
		durMs := int64(len([]rune(in.Text))*62 + 300)
		v4dSilenceTill.Store(time.Now().UnixMilli() + durMs)
		v4dMu.Lock(); v4dActiveVoice = in.Speaker
		v4dLastEvent = map[string]any{"speaker": in.Speaker, "voice": voice, "rate": rate, "coord_4d": c, "syntagmas": syns, "audio_duration_ms": durMs}
		v4dMu.Unlock()
		recordObserve("voice", "INFO", fmt.Sprintf("Silero 4D [%s/%s, rate=%s, %d мс, Z=%.1f]: %s", in.Speaker, voice, rate, durMs, c.Z, in.Text), durMs)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "barge_in": false, "state": v4dLastEvent})
	})
	mux.HandleFunc("POST /api/voice/4d_stop", func(w http.ResponseWriter, r *http.Request) {
		v4dBargeIn.Store(true)
		v4dSilenceTill.Store(0)
		v4dMu.Lock()
		v4dActiveVoice = ""
		v4dMu.Unlock()
		recordObserve("voice", "INFO", "Silero 4D: перебивание (barge-in)", 0)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "barge_in": true})
	})
	mux.HandleFunc("GET /api/voice/4d_state", func(w http.ResponseWriter, r *http.Request) {
		rem := v4dSilenceTill.Load() - time.Now().UnixMilli(); if rem < 0 { rem = 0 }
		v4dMu.RLock(); last := v4dLastEvent; act := v4dActiveVoice; v4dMu.RUnlock()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "organ": "Silero 4D Voice (v5_6_ru 140.8MB + VAD)", "barge_in": v4dBargeIn.Load(), "silence_remaining_ms": rem, "active_speaker": act, "last": last})
	})
}
