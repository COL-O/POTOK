package main

import (
	"encoding/json"
	"net"
	"net/http"
	"os"
	"path/filepath"
	"time"
)

type BasesConfig struct {
	CocoonID    string `json:"cocoon_id"`
	NativeSnap  string `json:"native_snapshot"`
	NativeWAL   string `json:"native_wal"`
	Cozo4DDB    string `json:"cozo_4d_db"`
	OnnxFrida   string `json:"onnx_frida"`
	OnnxTurbo   string `json:"onnx_turbo"`
	NatsURL     string `json:"nats_url"`
	OpenObserve string `json:"openobserve_url"`
	SileroURL   string `json:"silero_url"`
	ClickHouse  string `json:"clickhouse_url"`
	HubBridge   string `json:"hub_bridge_url"`
}

func resolveCocoonPath(p string) string {
	if filepath.IsAbs(p) {
		return p
	}
	return filepath.Join(baseMonolithDir(), p)
}

func loadBasesConfig() BasesConfig {
	c := BasesConfig{
		NativeSnap:  "native_db/snapshot.json",
		NativeWAL:   "native_db/native.wal",
		Cozo4DDB:    "native_db/cozo_4d.db",
		OnnxFrida:   "models/tolmach_go/rubert-mini-frida/model.onnx",
		OnnxTurbo:   "models/tolmach_go/rubert-tiny-turbo/model.onnx",
		NatsURL:     "127.0.0.1:4222",
		OpenObserve: "127.0.0.1:5080",
		SileroURL:   "127.0.0.1:8701",
		ClickHouse:  "127.0.0.1:8123",
		HubBridge:   "127.0.0.1:8200",
	}
	if b, err := os.ReadFile(filepath.Join(baseMonolithDir(), "configs", "bases.json")); err == nil {
		_ = json.Unmarshal(b, &c)
	}
	return c
}

func tcpAlive(addr string) bool {
	c, err := net.DialTimeout("tcp", addr, 250*time.Millisecond)
	if err != nil {
		return false
	}
	_ = c.Close()
	return true
}

func fileExists(p string) bool {
	st, err := os.Stat(resolveCocoonPath(p))
	return err == nil && st.Size() > 0
}

func registerBasesBridge(mux *http.ServeMux) {
	mux.HandleFunc("GET /api/bases/status", func(w http.ResponseWriter, r *http.Request) {
		cfg := loadBasesConfig()
		out := map[string]any{
			"ok":        true,
			"cocoon_id": cfg.CocoonID,
			"base_dir":  baseMonolithDir(),
			"local_bases": map[string]any{
				"native_snapshot_40k_gokan": fileExists(cfg.NativeSnap),
				"cozo_4d_hypergraph":        fileExists(cfg.Cozo4DDB),
				"onnx_rubert_frida":         fileExists(cfg.OnnxFrida),
				"onnx_rubert_turbo":         fileExists(cfg.OnnxTurbo),
			},
			"external_buses": map[string]any{
				"nats_4222":        tcpAlive(cfg.NatsURL),
				"openobserve_5080": tcpAlive(cfg.OpenObserve),
				"silero_8701":      tcpAlive(cfg.SileroURL),
				"clickhouse_8123":  tcpAlive(cfg.ClickHouse),
				"hub_8200":         tcpAlive(cfg.HubBridge),
			},
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(out)
	})
}
