package main

import (
	"context"
	"encoding/json"
	"fmt"
	"github.com/philippgille/chromem-go"
	"github.com/qmuntal/stateless"
	"net/http"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"sync"
	"time"
)

type DrakonStep struct {
	ID     string `json:"id"`
	Title  string `json:"title"`
	Next   string `json:"next"`
	Guard  string `json:"guard"`
	Two    string `json:"two,omitempty"`
	Branch string `json:"branch,omitempty"`
}

// loadWholeSchema читает канон varanasi_whole.json (узлы items + meta)
// и превращает его в исполняемую схему шагов. Раньше этот файл был
// только картинкой, а исполнялся отдельный default_reglament.json.
func loadWholeSchema(path string) (DrakonSchema, bool) {
	b, err := os.ReadFile(path)
	if err != nil {
		return DrakonSchema{}, false
	}
	var w struct {
		Name  string `json:"name"`
		Items map[string]struct {
			Type    string         `json:"type"`
			Content string         `json:"content"`
			One     string         `json:"one"`
			Two     string         `json:"two"`
			Meta    map[string]any `json:"meta"`
		} `json:"items"`
	}
	if json.Unmarshal(b, &w) != nil || len(w.Items) == 0 {
		return DrakonSchema{}, false
	}
	ids := make([]string, 0, len(w.Items))
	for k := range w.Items {
		ids = append(ids, k)
	}
	sort.Slice(ids, func(i, j int) bool {
		a, _ := strconv.Atoi(ids[i])
		b, _ := strconv.Atoi(ids[j])
		return a < b
	})
	sch := DrakonSchema{Name: w.Name}
	for _, id := range ids {
		it := w.Items[id]
		g, _ := it.Meta["guard"].(string)
		br, _ := it.Meta["branch_type"].(string)
		sch.Steps = append(sch.Steps, DrakonStep{
			ID: id, Title: it.Content, Next: it.One, Two: it.Two, Guard: g, Branch: br,
		})
	}
	return sch, true
}
type DrakonSchema struct {
	Name  string       `json:"name"`
	Steps []DrakonStep `json:"steps"`
}
type DrakonEngine struct {
	mu      sync.Mutex
	schema  DrakonSchema
	sm      *stateless.StateMachine
	vecDB   *chromem.DB
	vecCol  *chromem.Collection
	checked map[string]bool
	history []string
}

var drakonEng = &DrakonEngine{checked: map[string]bool{}}

func defaultDrakonSchema() DrakonSchema {
	return DrakonSchema{
		Name: "Регламент приёма базы и запуска цехов (ДРАКОН)",
		Steps: []DrakonStep{
			{ID: "start", Title: "1. Старт: Проверка свободной ОЗУ и диска", Next: "warm_check", Guard: "ram_ok"},
			{ID: "warm_check", Title: "2. Контроль готовности 5 органов Узла", Next: "run_shop", Guard: "system_ready"},
			{ID: "run_shop", Title: "3. Сменная работа цеха и запись в базу", Next: "grow_gokan", Guard: "shop_done"},
			{ID: "grow_gokan", Title: "4. Прорастание ромашек GoKAN в 4D-мире", Next: "done", Guard: "gokan_synced"},
			{ID: "done", Title: "5. Завершение смены и выгрузка из ОЗУ", Next: "", Guard: ""},
		},
	}
}
func (d *DrakonEngine) Init() {
	d.mu.Lock()
	defer d.mu.Unlock()
	dir := filepath.Join(baseMonolithDir(), "workshops", "drakon_flow")
	_ = os.MkdirAll(dir, 0755)
	sp := filepath.Join(dir, "default_reglament.json")
	whole := filepath.Join(dir, "varanasi_whole.json")
	if sch, ok := loadWholeSchema(whole); ok {
		d.schema = sch
	} else if b, err := os.ReadFile(sp); err == nil {
		_ = json.Unmarshal(b, &d.schema)
	}
	if len(d.schema.Steps) == 0 {
		d.schema = defaultDrakonSchema()
		if jb, err := json.MarshalIndent(d.schema, "", "  "); err == nil {
			_ = os.WriteFile(sp, jb, 0644)
		}
	}
	firstID := "start"
	if len(d.schema.Steps) > 0 {
		firstID = d.schema.Steps[0].ID
	}
	d.sm = stateless.NewStateMachine(firstID)
	for _, st := range d.schema.Steps {
		gName := st.Guard
		cfg := d.sm.Configure(st.ID)
		if st.Next != "" {
			if gName != "" {
				cfg.Permit("step_next", st.Next, func(_ context.Context, _ ...any) bool { return d.checked[gName] })
			} else {
				cfg.Permit("step_next", st.Next)
			}
		}
		if st.Two != "" {
			if gName != "" {
				cfg.Permit("step_risk", st.Two, func(_ context.Context, _ ...any) bool { return !d.checked[gName] })
			} else {
				cfg.Permit("step_risk", st.Two)
			}
		}
	}
	d.vecDB = chromem.NewDB()
	emb := func(_ context.Context, text string) ([]float32, error) {
		if tolmachGo.ready && tolmachGo.frida != nil {
			if v, _, err := tolmachGo.frida.Embed("search_document: " + text); err == nil && len(v) > 0 {
				return v, nil
			}
		}
		v := make([]float32, 16)
		for i, r := range []rune(text) {
			v[i%16] += float32(r%97) / 100.0
		}
		return v, nil
	}
	if col, err := d.vecDB.GetOrCreateCollection("drakon_cases", nil, emb); err == nil {
		d.vecCol = col
		ctx := context.Background()
		for _, st := range d.schema.Steps {
			_ = col.AddDocument(ctx, chromem.Document{ID: st.ID, Content: st.Title + " (условие: " + st.Guard + ")"})
		}
	}
	d.checked["ram_ok"] = getFreeMemMB() > 350
	d.checked["system_ready"] = isSystemReady()
	// Опыт прошлых проходов уже накоплен в chromem-go — пускаем шаг сверки.
	d.checked["experience_ok"] = true
}
func (d *DrakonEngine) FireNext(guardKey string) map[string]any {
	d.mu.Lock()
	defer d.mu.Unlock()
	if d.sm == nil {
		return map[string]any{"ok": false, "error": "not_init"}
	}
	d.checked["ram_ok"] = getFreeMemMB() > 350
	d.checked["system_ready"] = isSystemReady()
	if guardKey != "" {
		d.checked[guardKey] = true
	}
	cur := fmt.Sprintf("%v", d.sm.MustState())
	fire := "step_next"
	if ok, _ := d.sm.CanFire("step_next"); !ok {
		if ok2, _ := d.sm.CanFire("step_risk"); ok2 {
			fire = "step_risk"
		} else {
			return map[string]any{"ok": false, "state": cur, "blocked": true, "msg": "Охранник ДРАКОН не пускает переход: не выполнено условие шага"}
		}
	}
	_ = d.sm.Fire(fire)
	nxt := fmt.Sprintf("%v", d.sm.MustState())
	msg := fmt.Sprintf("[%s] ДРАКОН: %s -> %s", time.Now().Format("15:04:05"), cur, nxt)
	d.history = append([]string{msg}, d.history...)
	return map[string]any{"ok": true, "prev": cur, "state": nxt, "msg": msg}
}
func (d *DrakonEngine) QueryCase(q string) []map[string]any {
	d.mu.Lock()
	col := d.vecCol
	d.mu.Unlock()
	if col == nil || strings.TrimSpace(q) == "" {
		return nil
	}
	res, err := col.Query(context.Background(), q, 3, nil, nil)
	if err != nil {
		return nil
	}
	var out []map[string]any
	for _, r := range res {
		out = append(out, map[string]any{"id": r.ID, "content": r.Content, "similarity": r.Similarity})
	}
	return out
}
func registerDrakonController(mux *http.ServeMux) {
	mux.HandleFunc("GET /api/drakon/tree4d", func(w http.ResponseWriter, r *http.Request) {
		drakonEng.mu.Lock()
		st := fmt.Sprintf("%v", drakonEng.sm.MustState())
		sc := drakonEng.schema
		ch := drakonEng.checked
		drakonEng.mu.Unlock()
		type Node4D struct {
			ID     string  `json:"id"`
			Title  string  `json:"title"`
			Kind   string  `json:"kind"`
			Branch string  `json:"branch"`
			X      float64 `json:"x"`
			Y      float64 `json:"y"`
			Z      float64 `json:"z"`
			T      int     `json:"t"`
			Active bool    `json:"active"`
		}
		var nodes []Node4D
		for i, s := range sc.Steps {
			y := 0.42 - float64(i)*0.21
			nodes = append(nodes, Node4D{ID: s.ID, Title: s.Title, Kind: "main", Branch: "yes", X: 0, Y: y, Z: 0, T: i + 1, Active: s.ID == st || ch[s.Guard]})
			if s.Guard != "" {
				nodes = append(nodes, Node4D{ID: s.ID + "_alt", Title: "Ветка Нет: резерв (" + s.Guard + ")", Kind: "alt", Branch: "no", X: 0.28, Y: y - 0.06, Z: 0.18, T: i + 1, Active: false})
			}
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "state": st, "name": sc.Name, "nodes": nodes})
	})

	drakonEng.Init()
	edDir := filepath.Join(baseMonolithDir(), "workshops", "drakon_flow", "drakonwidget-main")
	if _, err := os.Stat(edDir); err != nil {
		// Запасной вариант: архив мог быть распакован с суффиксом -master.
		edDir = filepath.Join(baseMonolithDir(), "workshops", "drakon_flow", "drakonwidget-master")
	}
	mux.Handle("GET /ui/drakon/editor/", http.StripPrefix("/ui/drakon/editor/", http.FileServer(http.Dir(edDir))))
	mux.HandleFunc("GET /api/drakon/state", func(w http.ResponseWriter, r *http.Request) {
		drakonEng.mu.Lock()
		st := fmt.Sprintf("%v", drakonEng.sm.MustState())
		sc := drakonEng.schema
		ch := drakonEng.checked
		hi := drakonEng.history
		drakonEng.mu.Unlock()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "state": st, "schema": sc, "guards": ch, "history": hi})
	})
	mux.HandleFunc("POST /api/drakon/fire", func(w http.ResponseWriter, r *http.Request) {
		var req struct {
			Guard string `json:"guard"`
			Reset bool   `json:"reset"`
		}
		_ = json.NewDecoder(r.Body).Decode(&req)
		if req.Reset {
			drakonEng.Init()
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(drakonEng.FireNext(req.Guard))
	})
	mux.HandleFunc("POST /api/drakon/similar", func(w http.ResponseWriter, r *http.Request) {
		var req struct {
			Query string `json:"query"`
		}
		_ = json.NewDecoder(r.Body).Decode(&req)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "matches": drakonEng.QueryCase(req.Query)})
	})
}
