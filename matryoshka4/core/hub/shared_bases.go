package main

// shared_bases.go — общий слой баз организма с центром на :8200.
//
// До этого каждый кокон держал свою копию native_db (снапшот 40K GoKAN,
// гиперграф Cozo 4D, толмачи ONNX) — около 1.1 ГБ дублей, и никто не видел
// чужих изменений. Теперь центр:
//   1) знает, у кого какие базы и насколько они свежие (реестр);
//   2) раз в 5 минут выбирает самый свежий снапшот среди коконов и кладёт
//      его в shared_db/ как общий эталон;
//   3) объявляет обновление событием bases.sync в общей шине.
//
// Коконы не перезаписываются: их личные наработки (диалоги, планы) остаются
// у них, а общий эталон служит источником согласованного знания.

import (
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"sort"
	"time"
)

var sharedBasesDir = rootPath("shared_db")

type SharedBaseState struct {
	Source      string `json:"source"`
	SnapshotTS  string `json:"snapshot_ts"`
	SizeBytes   int64  `json:"size_bytes"`
	SyncedAt    string `json:"synced_at"`
	Candidates  int    `json:"candidates"`
	LastDept    string `json:"last_dept"`
}

func sharedBaseMeta() map[string]any {
	p := filepath.Join(sharedBasesDir, "hub_state.json")
	var st SharedBaseState
	if b, err := os.ReadFile(p); err == nil {
		_ = json.Unmarshal(b, &st)
	}
	exists := false
	var size int64
	var mtime string
	if fi, err := os.Stat(filepath.Join(sharedBasesDir, "snapshot.json")); err == nil {
		exists, size, mtime = true, fi.Size(), fi.ModTime().Format("01-02 15:04")
	}
	return map[string]any{
		"dir": sharedBasesDir, "present": exists, "size_mb": size / (1024 * 1024),
		"mtime": mtime, "source": st.Source, "synced_at": st.SyncedAt,
		"candidates": st.Candidates,
	}
}

// collectSnapshots находит снапшоты всех коконов и сортирует по свежести.
func collectSnapshots() []string {
	type cand struct {
		path string
		mod  time.Time
	}
	var cs []cand
	for _, d := range allDepts {
		p := filepath.Join(d.Dir, "native_db", "snapshot.json")
		if fi, err := os.Stat(p); err == nil && fi.Size() > 0 {
			cs = append(cs, cand{p, fi.ModTime()})
		}
	}
	sort.Slice(cs, func(i, j int) bool { return cs[i].mod.After(cs[j].mod) })
	out := make([]string, 0, len(cs))
	for _, c := range cs {
		out = append(out, c.path)
	}
	return out
}

func syncSharedBases() (string, error) {
	_ = os.MkdirAll(sharedBasesDir, 0755)
	cands := collectSnapshots()
	if len(cands) == 0 {
		return "", fmt.Errorf("нет снапшотов коконов")
	}
	newest := cands[0]
	nfi, err := os.Stat(newest)
	if err != nil {
		return "", err
	}
	target := filepath.Join(sharedBasesDir, "snapshot.json")
	if fi, err := os.Stat(target); err == nil && !nfi.ModTime().After(fi.ModTime()) {
		return "", nil // общий эталон уже не старше
	}
	tmp := target + ".tmp"
	src, err := os.Open(newest)
	if err != nil {
		return "", err
	}
	defer src.Close()
	dst, err := os.Create(tmp)
	if err != nil {
		return "", err
	}
	if _, err := io.Copy(dst, src); err != nil {
		dst.Close()
		os.Remove(tmp)
		return "", err
	}
	dst.Close()
	if err := os.Rename(tmp, target); err != nil {
		return "", err
	}
	dept := filepath.Base(filepath.Dir(filepath.Dir(newest)))
	st := SharedBaseState{
		Source: newest, SnapshotTS: nfi.ModTime().Format("2006-01-02 15:04:05"),
		SizeBytes: nfi.Size(), SyncedAt: time.Now().Format("2006-01-02 15:04:05"),
		Candidates: len(cands), LastDept: dept,
	}
	if b, err := json.MarshalIndent(st, "", "  "); err == nil {
		_ = os.WriteFile(filepath.Join(sharedBasesDir, "hub_state.json"), b, 0644)
	}
	orgBus.Emit("hub", "bases.sync", map[string]any{
		"dept": dept, "size_mb": nfi.Size() / (1024 * 1024),
		"candidates": len(cands), "snapshot_ts": st.SnapshotTS,
	})
	return dept, nil
}

func startSharedBasesLoop() {
	go func() {
		time.Sleep(20 * time.Second)
		for {
			if dept, err := syncSharedBases(); err == nil && dept != "" {
				recordObserve("bases", "INFO", "общий эталон обновлён из "+dept, 0)
			}
			time.Sleep(5 * time.Minute)
		}
	}()
}

func registerSharedBases(mux *http.ServeMux) {
	startSharedBasesLoop()

	mux.HandleFunc("GET /api/v3/bases/shared", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "shared": sharedBaseMeta()})
	})

	mux.HandleFunc("POST /api/v3/bases/sync", func(w http.ResponseWriter, r *http.Request) {
		dept, err := syncSharedBases()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		if err != nil {
			_ = json.NewEncoder(w).Encode(map[string]any{"ok": false, "error": err.Error()})
			return
		}
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "updated_from": dept, "shared": sharedBaseMeta()})
	})

	mux.HandleFunc("GET /api/v3/bases/registry", func(w http.ResponseWriter, r *http.Request) {
		rows := make([]map[string]any, 0)
		for _, m := range orgBus.Members() {
			row := map[string]any{
				"dept": m.Dept, "title": m.Title, "http_port": m.HTTPPort,
				"llm_port": m.LLMPort, "model": m.Model, "last_seen": m.LastSeen,
				"hits": m.Hits, "bases": m.Bases,
			}
			rows = append(rows, row)
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{
			"ok": true, "center": "http://127.0.0.1:8200", "members": rows,
			"shared": sharedBaseMeta(), "candidates": len(collectSnapshots()),
		})
	})
}
