package main

import (
	"encoding/json"
	"fmt"
	"net"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"sync"
	"time"
)

type MeshBusManager struct {
	mu        sync.Mutex
	natsCmd   *exec.Cmd
	dnsCmd    *exec.Cmd
	yggCmd    *exec.Cmd
	yggAddr   string
	natsUp    bool
	dnsUp     bool
	yggUp     bool
	startedAt string
}

var meshBus = &MeshBusManager{}

func (m *MeshBusManager) StartAll() map[string]any {
	m.mu.Lock()
	defer m.mu.Unlock()
	b := baseMonolithDir()
	ws := filepath.Join(b, "workshops", "mesh_exchange")
	_ = os.MkdirAll(filepath.Join(ws, "nats_data"), 0755)
	if m.yggAddr == "" {
		if out, err := exec.Command(filepath.Join(b, "bin", "yggdrasil"), "-useconffile", filepath.Join(ws, "yggdrasil.conf"), "-address").CombinedOutput(); err == nil {
			m.yggAddr = strings.TrimSpace(string(out))
		}
	}
	// Раньше код только читал адрес (-address) и завершался, а сам узел
	// Yggdrasil не работал. Теперь поднимаем демон как часть эфира.
	if !m.yggUp {
		cmd := exec.Command(filepath.Join(b, "bin", "yggdrasil"), "-useconffile", filepath.Join(ws, "yggdrasil.conf"))
		if err := cmd.Start(); err == nil {
			m.yggCmd = cmd
			m.yggUp = true
		}
	}
	if !m.natsUp {
		cmd := exec.Command(filepath.Join(b, "bin", "nats-server"), "-c", filepath.Join(ws, "nats.conf"))
		if err := cmd.Start(); err == nil {
			m.natsCmd = cmd
			m.natsUp = true
		}
	}
	if !m.dnsUp {
		cmd := exec.Command(filepath.Join(b, "bin", "coredns"), "-conf", filepath.Join(ws, "Corefile"))
		if err := cmd.Start(); err == nil {
			m.dnsCmd = cmd
			m.dnsUp = true
		}
	}
	if m.startedAt == "" {
		m.startedAt = time.Now().Format("15:04:05")
	}
	return m.Status()
}
func wsSockDir() string {
	return filepath.Join(baseMonolithDir(), "workshops", "mesh_exchange")
}

func (m *MeshBusManager) Status() map[string]any {
	natsPing := false
	if c, err := net.DialTimeout("tcp", "127.0.0.1:4222", 250*time.Millisecond); err == nil {
		natsPing = true
		_ = c.Close()
	}
	dnsPing := false
	if c, err := net.DialTimeout("udp", "127.0.0.1:1053", 250*time.Millisecond); err == nil {
		dnsPing = true
		_ = c.Close()
	}
	yggPing := false
	if _, err := os.Stat(filepath.Join(wsSockDir(), "yggdrasil.sock")); err == nil {
		yggPing = true
	}
	return map[string]any{
		"ok": true, "yggdrasil_ipv6": m.yggAddr, "yggdrasil_up": yggPing, "nats_4222": natsPing, "coredns_1053": dnsPing,
		"domains":    []string{"node.dom", "world4d.dom", "workshops.dom", "drakon.dom", "sklad.dom"},
		"started_at": m.startedAt,
	}
}
func registerMeshBus(mux *http.ServeMux) {
	go func() { time.Sleep(1500 * time.Millisecond); meshBus.StartAll() }()
	mux.HandleFunc("GET /api/mesh/status", func(w http.ResponseWriter, r *http.Request) {
		m := meshBus.Status()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(m)
	})
	mux.HandleFunc("POST /api/mesh/start", func(w http.ResponseWriter, r *http.Request) {
		m := meshBus.StartAll()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(m)
	})
	mux.HandleFunc("POST /api/mesh/croc_pack", func(w http.ResponseWriter, r *http.Request) {
		b := baseMonolithDir()
		snap := filepath.Join(b, "native_db_data", "snapshot.json")
		code := fmt.Sprintf("varanasi-%d", time.Now().Unix()%10000)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "file": snap, "cmd": filepath.Join(b, "bin", "croc") + " send --local --code " + code + " " + snap, "code": code})
	})
}
