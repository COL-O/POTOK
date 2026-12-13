package main

// col_canon.go — машинный канон языка COL-4D, валидатор и реестр схем.
//
// Человеческое описание языка лежит в docs/COL-4D-КАНОН.md, машинное —
// в configs/col_canon.json. Здесь канон оживает: он проверяет схемы коконов
// и собирает общий реестр образов, чтобы «единый язык» был не пожеланием,
// а работающим правилом.

import (
	"encoding/json"
	"fmt"
	"math"
	"net/http"
	"os"
	"sort"
	"strings"
	"sync"
	"time"
)

type CanonAxis struct {
	Name   string    `json:"name"`
	Source string    `json:"source"`
	Range  []float64 `json:"range"`
}

type CanonTier struct {
	Tier    int    `json:"tier"`
	Name    string `json:"name"`
	Meaning string `json:"meaning"`
}

type CanonKind struct {
	ID    string `json:"id"`
	Title string `json:"title"`
	Shape string `json:"shape"`
	In    int    `json:"in"`
	Out   int    `json:"out"`
	Color string `json:"color"`
}

type CanonBranch struct {
	ID      string `json:"id"`
	Title   string `json:"title"`
	Side    string `json:"side"`
	Meaning string `json:"meaning"`
}

type CanonRule struct {
	ID   string `json:"id"`
	Text string `json:"text"`
}

type ColCanon struct {
	Version   string                 `json:"version"`
	Name      string                 `json:"name"`
	FullName  string                 `json:"full_name"`
	Purpose   string                 `json:"purpose"`
	Axes      map[string]CanonAxis   `json:"axes"`
	Tiers     []CanonTier            `json:"tiers"`
	Kinds     []CanonKind            `json:"kinds"`
	Branches  []CanonBranch          `json:"branches"`
	Rules     []CanonRule            `json:"rules"`
	Semantics map[string]string      `json:"semantics"`
	URA       map[string]any         `json:"ura"`
	Field     map[string]any         `json:"field"`
	Variants  map[string]any         `json:"variants"`
	Production map[string]any        `json:"production"`
	Prompt    string                 `json:"prompt"`
	Example   map[string]any         `json:"example"`
}

var colCanon = loadColCanon()

func loadColCanon() *ColCanon {
	c := &ColCanon{}
	b, err := os.ReadFile(hubPath("configs", "col_canon.json"))
	if err == nil {
		_ = json.Unmarshal(b, c)
	}
	if c.Version == "" {
		c.Version = "1.0"
		c.Name = "COL-4D"
	}
	return c
}

func (c *ColCanon) kindByID(id string) (CanonKind, bool) {
	for _, k := range c.Kinds {
		if k.ID == id {
			return k, true
		}
	}
	return CanonKind{}, false
}

func (c *ColCanon) branchByID(id string) (CanonBranch, bool) {
	for _, b := range c.Branches {
		if b.ID == id {
			return b, true
		}
	}
	return CanonBranch{}, false
}

// Validate проверяет схему по 14 правилам канона и возвращает список нарушений.
func (c *ColCanon) Validate(nodes []ColObraz, edges []ColEdge) []string {
	var v []string
	byID := map[string]*ColObraz{}
	for i := range nodes {
		n := &nodes[i]
		if _, dup := byID[n.ID]; dup {
			v = append(v, fmt.Sprintf("R9: повтор id %q", n.ID))
		}
		byID[n.ID] = n
	}
	if len(byID) == 0 {
		return []string{"схема пуста: нет ни одного узла"}
	}

	kindOf := func(id string) string {
		if n := byID[id]; n != nil {
			return n.Kind
		}
		return ""
	}

	// R1, R2: начало и конец
	starts, ends := 0, 0
	for _, n := range nodes {
		if n.Kind == "start" {
			starts++
		}
		if n.Kind == "end" {
			ends++
		}
		if n.Kind != "" {
			if _, ok := c.kindByID(n.Kind); !ok {
				v = append(v, fmt.Sprintf("вид узла %q не входит в канон", n.Kind))
			}
		}
		if n.Tier < 1 || n.Tier > 6 {
			v = append(v, fmt.Sprintf("R7: узел %q tier=%d вне 1..6", n.ID, n.Tier))
		}
		if strings.TrimSpace(n.Title) == "" {
			v = append(v, fmt.Sprintf("R8: узел %q без title", n.ID))
		}
		if n.X < -1 || n.X > 1 || n.Z < -1 || n.Z > 1 || n.Y < -0.7 || n.Y > 0.95 || n.W < -0.95 || n.W > 1.2 {
			v = append(v, fmt.Sprintf("R11: узел %q вне 4D-диапазона", n.ID))
		}
	}
	if starts != 1 {
		v = append(v, fmt.Sprintf("R1: начало должно быть одно, найдено %d", starts))
	}
	if ends == 0 {
		v = append(v, "R2: в схеме нет end")
	}

	// Индексы входов/выходов
	out := map[string][]ColEdge{}
	inCount := map[string]int{}
	for _, e := range edges {
		out[e.Src] = append(out[e.Src], e)
		inCount[e.Dst]++
		if _, ok := c.branchByID(e.Branch); !ok {
			v = append(v, fmt.Sprintf("ветвь %q не входит в канон", e.Branch))
		}
		if e.Branch == "risk_right" && kindOf(e.Src) != "question" {
			v = append(v, fmt.Sprintf("R10: risk_right из узла %q (%s), а не из question", e.Src, kindOf(e.Src)))
		}
		if byID[e.Src] == nil || byID[e.Dst] == nil {
			v = append(v, fmt.Sprintf("ребро %q->%q ссылается на несуществующий узел", e.Src, e.Dst))
		}
	}

	for _, n := range nodes {
		if n.Kind == "question" {
			es := out[n.ID]
			if len(es) != 2 {
				v = append(v, fmt.Sprintf("R3: у question %q %d ветвей, нужно 2", n.ID, len(es)))
			}
			hasMain, hasRisk := false, false
			for _, e := range es {
				if e.Branch == "shampur" {
					hasMain = true
				}
				if e.Branch == "risk_right" {
					hasRisk = true
				}
			}
			if len(es) == 2 && (!hasMain || !hasRisk) {
				v = append(v, fmt.Sprintf("R3: у question %q нет пары shampur/risk_right", n.ID))
			}
			// R6: обе ветви должны дойти до merge/end
			for _, e := range es {
				if !reachesMergeOrEnd(e.Dst, out, kindOf, map[string]bool{}) {
					v = append(v, fmt.Sprintf("R6: ветвь %q->%q не сходится в merge/end", e.Src, e.Dst))
				}
			}
		}
		if n.Kind != "start" && n.Kind != "comment" && n.Kind != "star" && n.Kind != "conglomerate" && inCount[n.ID] == 0 {
			v = append(v, fmt.Sprintf("R4: у узла %q нет входа", n.ID))
		}
	}

	// R5: достижимость от start
	startID := ""
	for _, n := range nodes {
		if n.Kind == "start" {
			startID = n.ID
			break
		}
	}
	if startID != "" {
		seen := map[string]bool{}
		var walk func(string)
		walk = func(id string) {
			if seen[id] {
				return
			}
			seen[id] = true
			for _, e := range out[id] {
				walk(e.Dst)
			}
		}
		walk(startID)
		for _, n := range nodes {
			if n.Kind != "comment" && !seen[n.ID] {
				v = append(v, fmt.Sprintf("R5: узел %q недостижим от start", n.ID))
			}
		}
	}

	// R12: наложение образов в 4D
	type pt struct{ x, y, z, w int64 }
	seenPt := map[pt]string{}
	for _, n := range nodes {
		p := pt{int64(math.Round(n.X * 1000)), int64(math.Round(n.Y * 1000)), int64(math.Round(n.Z * 1000)), int64(math.Round(n.W * 1000))}
		if n.X == 0 && n.Y == 0 && n.Z == 0 && n.W == 0 {
			continue // координаты ещё не рассчитаны
		}
		if other, ok := seenPt[p]; ok {
			v = append(v, fmt.Sprintf("R12: узлы %q и %q накладываются в 4D", other, n.ID))
		}
		seenPt[p] = n.ID
	}
	return v
}

func reachesMergeOrEnd(id string, out map[string][]ColEdge, kindOf func(string) string, seen map[string]bool) bool {
	if seen[id] {
		return false
	}
	seen[id] = true
	k := kindOf(id)
	if k == "merge" || k == "end" || k == "star" || k == "conglomerate" {
		return true
	}
	for _, e := range out[id] {
		if reachesMergeOrEnd(e.Dst, out, kindOf, seen) {
			return true
		}
	}
	return false
}

// ---------------- Реестр схем копий ----------------

type ColSchemeInfo struct {
	Dept       string   `json:"dept"`
	TS         string   `json:"ts"`
	Nodes      int      `json:"nodes"`
	Edges      int      `json:"edges"`
	Violations int      `json:"violations"`
	Problems   []string `json:"problems,omitempty"`
	Head       string   `json:"head"`
}

var (
	colSchemesMu sync.RWMutex
	colSchemes   = map[string]ColSchemeInfo{}
)

func applyColScheme(from string, payload any) {
	raw, err := json.Marshal(payload)
	if err != nil {
		return
	}
	var sch struct {
		Nodes []ColObraz `json:"nodes"`
		Edges []ColEdge  `json:"edges"`
		Title string     `json:"title"`
	}
	if json.Unmarshal(raw, &sch) != nil || len(sch.Nodes) == 0 {
		return
	}
	problems := colCanon.Validate(sch.Nodes, sch.Edges)
	head := sch.Title
	if head == "" && len(sch.Nodes) > 0 {
		head = sch.Nodes[0].Title
	}
	info := ColSchemeInfo{
		Dept: from, TS: time.Now().Format("15:04:05"),
		Nodes: len(sch.Nodes), Edges: len(sch.Edges),
		Violations: len(problems), Problems: problems, Head: truncRunes(head, 80),
	}
	colSchemesMu.Lock()
	colSchemes[from] = info
	colSchemesMu.Unlock()
	if len(problems) > 0 {
		orgBus.emitLocal("hub", "col.violation", map[string]any{"dept": from, "count": len(problems), "first": problems[0]})
	}
}

// PublishScheme отправляет схему в общую шину: её увидят реестр и все копии.
func (e *ColEngine) PublishScheme(from, title string) int {
	e.mu.RLock()
	nodes := make([]ColObraz, 0, len(e.order))
	for _, id := range e.order {
		if n := e.nodes[id]; n != nil {
			nodes = append(nodes, *n)
		}
	}
	edges := append([]ColEdge(nil), e.edges...)
	e.mu.RUnlock()
	if len(nodes) == 0 {
		return 0
	}
	orgBus.Emit(from, "col.obraz", map[string]any{
		"title": title, "nodes": nodes, "edges": edges,
	})
	return len(nodes)
}

func colRegistry() []ColSchemeInfo {
	colSchemesMu.RLock()
	defer colSchemesMu.RUnlock()
	out := make([]ColSchemeInfo, 0, len(colSchemes))
	for _, s := range colSchemes {
		out = append(out, s)
	}
	sort.Slice(out, func(i, j int) bool { return out[i].Dept < out[j].Dept })
	return out
}

// ---------------- API ----------------

func registerColCanon(mux *http.ServeMux) {
	mux.HandleFunc("GET /api/col/canon", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "canon": colCanon})
	})

	mux.HandleFunc("POST /api/col/validate", func(w http.ResponseWriter, r *http.Request) {
		var in struct {
			Nodes []ColObraz `json:"nodes"`
			Edges []ColEdge  `json:"edges"`
		}
		_ = json.NewDecoder(r.Body).Decode(&in)
		problems := colCanon.Validate(in.Nodes, in.Edges)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": len(problems) == 0, "count": len(problems), "problems": problems})
	})

	mux.HandleFunc("GET /api/v3/col/registry", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{
			"ok": true, "canon_version": colCanon.Version,
			"center": "http://127.0.0.1:8200", "schemes": colRegistry(),
		})
	})

	mux.HandleFunc("POST /api/col/validate_current", func(w http.ResponseWriter, r *http.Request) {
		colEngine.mu.RLock()
		nodes := make([]ColObraz, 0, len(colEngine.order))
		for _, id := range colEngine.order {
			if n := colEngine.nodes[id]; n != nil {
				nodes = append(nodes, *n)
			}
		}
		edges := append([]ColEdge(nil), colEngine.edges...)
		colEngine.mu.RUnlock()
		problems := colCanon.Validate(nodes, edges)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": len(problems) == 0, "nodes": len(nodes), "count": len(problems), "problems": problems})
	})
}
