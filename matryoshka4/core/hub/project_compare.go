package main

// project_compare.go — два потока Cozo: «что есть» и «полный образ».
//
// Замысел производства: есть реальность (что реально собрано, что лежит на
// складе, какие цеха работают) и есть образ-проект — полная структура объекта
// от винтика и гаечки до цехов и организации. Cozo стоит отдельно по роли:
// она не хранит ни то, ни другое, она их СЛИЧАЕТ.
//
// Результат слияния:
//   * совпало — это своя 4D-проекция, реальность;
//   * не достаёт — ветка с полупрозрачной точкой образа (ghost): то, что
//     должно быть, но чего пока нет;
//   * лишнее — есть в реальности, но не предусмотрено образом.
//
// Когда совпадение полное (100%), рождается событие «УРА!!» — ura.achieved.
// Пока не полное — project.gap со списком призраков.

import (
	"encoding/json"
	"net/http"
	"sort"
	"strings"
	"sync"
	"time"
)

type ProjectNode struct {
	ID       string         `json:"id"`
	Title    string         `json:"title"`
	Qty      float64        `json:"qty"`
	Props    map[string]any `json:"props"`
	Children []ProjectNode  `json:"children"`
}

type CompareGap struct {
	Path   string  `json:"path"`
	ID     string  `json:"id"`
	Title  string  `json:"title"`
	Kind   string  `json:"kind"` // missing | extra | mismatch
	Need   float64 `json:"need,omitempty"`
	Have   float64 `json:"have,omitempty"`
	Detail string  `json:"detail,omitempty"`
	Ghost  bool    `json:"ghost,omitempty"`
}

type CompareResult struct {
	OK       bool         `json:"ok"`
	Percent  float64      `json:"percent"`
	URA      bool         `json:"ura"`
	Matched  int          `json:"matched"`
	Missing  int          `json:"missing"`
	Extra    int          `json:"extra"`
	Mismatch int          `json:"mismatch"`
	Gaps     []CompareGap `json:"gaps"`
	Event    string       `json:"event"`
	TS       string       `json:"ts"`
}

var (
	compareMu   sync.RWMutex
	lastCompare *CompareResult
)

func nodeKey(n ProjectNode) string {
	if strings.TrimSpace(n.ID) != "" {
		return n.ID
	}
	return n.Title
}

func nodePath(parent, key string) string {
	if parent == "" {
		return key
	}
	return parent + "/" + key
}

// compareTrees сличает эталон (target) с реальностью (actual).
func compareTrees(target, actual ProjectNode) CompareResult {
	res := CompareResult{TS: time.Now().Format("15:04:05"), Event: "project.gap"}
	var walk func(t, a ProjectNode, path string, aExists bool)
	walk = func(t, a ProjectNode, path string, aExists bool) {
		key := nodeKey(t)
		p := nodePath(path, key)
		if !aExists {
			res.Missing++
			res.Gaps = append(res.Gaps, CompareGap{
				Path: p, ID: t.ID, Title: t.Title, Kind: "missing",
				Detail: "нет в реальности — полупрозрачная точка образа", Ghost: true,
				Need: t.Qty,
			})
			for _, ch := range t.Children {
				walk(ch, ProjectNode{}, p, false)
			}
			return
		}
		res.Matched++
		if t.Qty > 0 && a.Qty > 0 && a.Qty < t.Qty {
			res.Mismatch++
			res.Gaps = append(res.Gaps, CompareGap{
				Path: p, ID: t.ID, Title: t.Title, Kind: "mismatch",
				Need: t.Qty, Have: a.Qty, Detail: "недостача количества", Ghost: true,
			})
		}
		// Дети: сличаем по id (или title, если id пуст).
		aIdx := map[string]ProjectNode{}
		for _, ch := range a.Children {
			aIdx[nodeKey(ch)] = ch
		}
		for _, ch := range t.Children {
			ach, ok := aIdx[nodeKey(ch)]
			walk(ch, ach, p, ok)
		}
		// Лишнее в реальности.
		tIdx := map[string]bool{}
		for _, ch := range t.Children {
			tIdx[nodeKey(ch)] = true
		}
		for _, ch := range a.Children {
			if !tIdx[nodeKey(ch)] {
				res.Extra++
				res.Gaps = append(res.Gaps, CompareGap{
					Path: nodePath(p, nodeKey(ch)), ID: ch.ID, Title: ch.Title,
					Kind: "extra", Detail: "есть в реальности, но не предусмотрено образом",
					Have: ch.Qty,
				})
			}
		}
	}
	walk(target, actual, "", true)

	total := res.Matched + res.Missing + res.Mismatch
	if total > 0 {
		res.Percent = float64(res.Matched) / float64(total) * 100
	}
	if res.Missing == 0 && res.Mismatch == 0 {
		res.URA = true
		res.Event = "ura.achieved"
	}
	res.OK = true
	sort.Slice(res.Gaps, func(i, j int) bool { return res.Gaps[i].Path < res.Gaps[j].Path })
	return res
}

func saveCompareToCozo(res CompareResult, target, actual ProjectNode) {
	if !cozo4D.ready {
		return
	}
	tb, err1 := json.Marshal(target)
	ab, err2 := json.Marshal(actual)
	rb, err3 := json.Marshal(res)
	if err1 != nil || err2 != nil || err3 != nil {
		return
	}
	cozo4D.mu.Lock()
	_, _ = cozo4D.runQ(":create project_compare { id: String => target: String, actual: String, result: String, updated_at: String }", nil)
	_, _ = cozo4D.runQ("?[id, target, actual, result, updated_at] <- [['last', $t, $a, $r, $u]]\n:put project_compare { id => target, actual, result, updated_at}",
		map[string]any{"t": string(tb), "a": string(ab), "r": string(rb), "u": time.Now().Format(time.RFC3339)})
	cozo4D.mu.Unlock()
}

func registerProjectCompare(mux *http.ServeMux) {
	mux.HandleFunc("POST /api/v3/project/compare", func(w http.ResponseWriter, r *http.Request) {
		var in struct {
			Target ProjectNode `json:"target"`
			Actual ProjectNode `json:"actual"`
		}
		if err := json.NewDecoder(r.Body).Decode(&in); err != nil || nodeKey(in.Target) == "" {
			http.Error(w, "нужен target (образ проекта) и actual (что есть)", 400)
			return
		}
		res := compareTrees(in.Target, in.Actual)
		saveCompareToCozo(res, in.Target, in.Actual)
		compareMu.Lock()
		lastCompare = &res
		compareMu.Unlock()
		if res.URA {
			orgBus.Emit("cozo4d", "ura.achieved", map[string]any{
				"project": in.Target.Title, "percent": res.Percent,
				"matched": res.Matched,
			})
		} else {
			orgBus.Emit("cozo4d", "project.gap", map[string]any{
				"project": in.Target.Title, "percent": res.Percent,
				"missing": res.Missing, "mismatch": res.Mismatch, "extra": res.Extra,
				"ghosts": res.Gaps,
			})
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(res)
	})

	mux.HandleFunc("GET /api/v3/project/last", func(w http.ResponseWriter, r *http.Request) {
		compareMu.RLock()
		res := lastCompare
		compareMu.RUnlock()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		if res == nil {
			_ = json.NewEncoder(w).Encode(map[string]any{"ok": false, "error": "сравнений ещё не было"})
			return
		}
		_ = json.NewEncoder(w).Encode(res)
	})
}
