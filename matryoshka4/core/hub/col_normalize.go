package main

// col_normalize.go — приведение свободной схемы модели к канону COL-4D.
//
// Слабая модель (LFM2.5-1.2B) отвечает как умеет: вид узла "cell", плоские
// ярусы, ни начала, ни конца. Канон при этом нельзя нарушать — иначе схема
// не читается и не принимается общим пространством. Этот файл — «редактор»,
// который доводит ответ модели до канона, ничего не выдумывая по смыслу:
//   * вид узла приводится к каноническому словарю;
//   * добавляется единственное начало и хотя бы один конец;
//   * висячие узлы получают вход, листья — выход в конец;
//   * у каждого вопроса появляется вторая ветвь (риск), если её не было;
//   * ярусы разносятся по этажам 1..6.
//
// После этого схема проходит валидатор канона (col_canon.go) или честно
// показывает, что именно осталось нарушенным.

import (
	"fmt"
	"math"
	"sort"
	"strings"
	"time"
)

// canonKind сводит свободные названия видов к канону COL-4D.
func canonKind(k string) string {
	kk := strings.ToLower(strings.TrimSpace(k))
	switch kk {
	case "start", "end", "action", "question", "merge", "loop",
		"desk", "dept", "shop", "star", "conglomerate", "comment":
		return kk
	case "cell", "brick", "step", "operation", "process", "data",
		"knowledge", "base", "db", "doc", "task", "work":
		return "action"
	case "if", "check", "decision", "condition", "diamond", "branch":
		return "question"
	case "note", "text", "explanation", "remark", "info":
		return "comment"
	case "result", "finish", "goal", "output":
		return "end"
	case "begin", "entry", "init", "input":
		return "start"
	case "tool", "workbench", "machine", "device":
		return "desk"
	case "team", "department", "role", "worker", "person":
		return "dept"
	case "workshop", "area", "site", "zone":
		return "shop"
	}
	switch {
	case strings.Contains(kk, "quest"), strings.Contains(kk, "if"),
		strings.Contains(kk, "вопрос"), strings.Contains(kk, "провер"):
		return "question"
	case strings.Contains(kk, "start"), strings.Contains(kk, "начал"):
		return "start"
	case strings.Contains(kk, "end"), strings.Contains(kk, "конец"), strings.Contains(kk, "итог"):
		return "end"
	}
	return "action"
}

// Count возвращает число узлов схемы.
func (e *ColEngine) Count() int {
	e.mu.RLock()
	defer e.mu.RUnlock()
	return len(e.order)
}

func (e *ColEngine) newIDLocked(prefix string) string {
	for i := 0; ; i++ {
		id := fmt.Sprintf("%s_%d_%d", prefix, time.Now().UnixNano()%100000, i)
		if e.nodes[id] == nil {
			return id
		}
	}
}

// makeNodeLocked создаёт узел с 4D-координатами, не беря блокировку повторно.
func (e *ColEngine) makeNodeLocked(kind, title, explain string, tier int) *ColObraz {
	if tier < 1 {
		tier = 1
	}
	if tier > 6 {
		tier = 6
	}
	id := e.newIDLocked("col")
	c4 := compute4DCoord(title + " " + explain)
	n := &ColObraz{
		ID: id, Tier: tier, Kind: kind, Title: title, Explain: explain,
		X: 0, Y: math.Round((-0.72+float64(tier-1)*0.33)*1000) / 1000, Z: 0,
		W:        math.Round((-0.8+float64(tier-1)*0.42)*1000) / 1000,
		KanNode:  c4.KanNode, Zone: c4.Zone, URA: false,
		UpdatedAt: time.Now().Format("15:04:05"),
	}
	e.nodes[id] = n
	return n
}

// NormalizeToCanon доводит текущую схему до канона. Возвращает число узлов.
func (e *ColEngine) NormalizeToCanon() int {
	e.mu.Lock()
	defer e.mu.Unlock()
	if len(e.order) == 0 {
		return 0
	}

	// 1. Виды и ярусы.
	maxT := 1
	for _, id := range e.order {
		n := e.nodes[id]
		if n == nil {
			continue
		}
		n.Kind = canonKind(n.Kind)
		if strings.TrimSpace(n.Title) == "" {
			n.Title = "Шаг"
		}
		if n.Tier < 1 {
			n.Tier = 1
		}
		if n.Tier > 6 {
			n.Tier = 6
		}
		if n.Tier > maxT {
			maxT = n.Tier
		}
	}
	if maxT <= 1 && len(e.order) > 1 {
		k := len(e.order)
		for i, id := range e.order {
			if n := e.nodes[id]; n != nil {
				n.Tier = 1 + i*5/(k-1)
			}
		}
	}

	// 2. Ровно одно начало.
	var startID string
	var starts []string
	for _, id := range e.order {
		if n := e.nodes[id]; n != nil && n.Kind == "start" {
			starts = append(starts, id)
		}
	}
	if len(starts) == 0 {
		n := e.makeNodeLocked("start", "Начало", "Точка входа процесса", 1)
		startID = n.ID
		e.order = append([]string{startID}, e.order...)
	} else {
		startID = starts[0]
		for _, id := range starts[1:] {
			if n := e.nodes[id]; n != nil {
				n.Kind = "action"
			}
		}
		e.nodes[startID].Tier = 1
	}

	// 3. Хотя бы один конец.
	var endID string
	var ends []string
	for _, id := range e.order {
		if n := e.nodes[id]; n != nil && n.Kind == "end" {
			ends = append(ends, id)
		}
	}
	if len(ends) == 0 {
		n := e.makeNodeLocked("end", "Конец", "Процесс завершён, результат получен", 6)
		endID = n.ID
		e.order = append(e.order, endID)
	} else {
		endID = ends[0]
		for _, id := range ends[1:] {
			if n := e.nodes[id]; n != nil {
				n.Kind = "star"
			}
		}
		e.nodes[endID].Tier = 6
	}

	// 4. Счётчики связей.
	inCount := map[string]int{}
	outCount := map[string]int{}
	for _, ed := range e.edges {
		inCount[ed.Dst]++
		outCount[ed.Src]++
	}
	hasEdge := func(src, dst string) bool {
		for _, ed := range e.edges {
			if ed.Src == src && ed.Dst == dst {
				return true
			}
		}
		return false
	}
	addEdge := func(src, dst, branch string) {
		if src == "" || dst == "" || src == dst || hasEdge(src, dst) {
			return
		}
		e.edges = append(e.edges, ColEdge{Src: src, Dst: dst, Branch: branch})
		inCount[dst]++
		outCount[src]++
	}

	// 5. Шампур: последовательная цепочка по порядку узлов.
	prev := ""
	for _, id := range e.order {
		n := e.nodes[id]
		if n == nil || n.Kind == "comment" || id == startID {
			continue
		}
		if inCount[id] == 0 && prev != "" {
			addEdge(prev, id, "shampur")
		} else if inCount[id] == 0 && prev == "" {
			addEdge(startID, id, "shampur")
		}
		prev = id
	}

	// 6. Висячие узлы получают вход от начала.
	for _, id := range e.order {
		n := e.nodes[id]
		if n == nil || id == startID || n.Kind == "comment" {
			continue
		}
		if inCount[id] == 0 {
			addEdge(startID, id, "shampur")
		}
	}

	// 7. Листья ведут в конец (кроме терминальных видов и комментариев).
	for _, id := range e.order {
		n := e.nodes[id]
		if n == nil || id == endID {
			continue
		}
		switch n.Kind {
		case "end", "star", "conglomerate", "comment":
			continue
		}
		if outCount[id] == 0 {
			addEdge(id, endID, "shampur")
		}
	}
	if inCount[endID] == 0 {
		addEdge(startID, endID, "shampur")
	}

	// 8. У вопроса обязаны быть обе ветви.
	for _, id := range e.order {
		n := e.nodes[id]
		if n == nil || n.Kind != "question" {
			continue
		}
		var outs []ColEdge
		for _, ed := range e.edges {
			if ed.Src == id {
				outs = append(outs, ed)
			}
		}
		hasMain, hasRisk := false, false
		for _, ed := range outs {
			if ed.Branch == "shampur" {
				hasMain = true
			}
			if ed.Branch == "risk_right" {
				hasRisk = true
			}
		}
		if !hasMain {
			// Основной ход — к следующему по порядку узлу или в конец.
			next := ""
			seen := false
			for _, oid := range e.order {
				if oid == id {
					seen = true
					continue
				}
				if seen {
					if on := e.nodes[oid]; on != nil && on.Kind != "comment" && on.ID != endID {
						next = oid
						break
					}
				}
			}
			if next == "" {
				next = endID
			}
			addEdge(id, next, "shampur")
		}
		if !hasRisk {
			addEdge(id, endID, "risk_right")
		}
	}

	// 8.5. Риск-ветвь разрешена только из вопроса (R10).
	for i := range e.edges {
		if e.edges[i].Branch != "risk_right" {
			continue
		}
		if src := e.nodes[e.edges[i].Src]; src == nil || src.Kind != "question" {
			e.edges[i].Branch = "shampur"
		}
	}

	// 9. Сортировка порядка: начало, затем остальные по исходному порядку, конец.
	ordered := make([]string, 0, len(e.order))
	ordered = append(ordered, startID)
	for _, id := range e.order {
		if id != startID && id != endID {
			ordered = append(ordered, id)
		}
	}
	ordered = append(ordered, endID)
	e.order = ordered

	// 10. Рёбра — в стабильном порядке для читаемого экспорта.
	sort.SliceStable(e.edges, func(i, j int) bool {
		if e.edges[i].Src == e.edges[j].Src {
			return e.edges[i].Dst < e.edges[j].Dst
		}
		return e.edges[i].Src < e.edges[j].Src
	})
	return len(e.order)
}
