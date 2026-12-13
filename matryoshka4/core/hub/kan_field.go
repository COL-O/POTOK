package main

// kan_field.go — общее поле 400 000 «ромашек» GoKAN и наблюдатель гармонии.
//
// Устройство по замыслу:
//   * у каждой базы свой вектор на 40 000 узлов — 10 копий дают 400 000;
//   * копия — фрактал: маленькое повторяет большое, большое знает про маленькое;
//   * узлы сидят на пересечениях логических потоков баз — это места, где
//     сходятся векторы разных копий (общий объект в колониях двух и более баз);
//   * вместе с двумя толмачами (rubert-mini-frida, rubert-tiny-turbo) поле
//     подсвечивает ответ ещё до того, как основная модель получила вопрос;
//   * наблюдатель «Силера» смотрит на поле сверху: следит за стабильностью
//     и отмечает всплески отклонений.
//
// Коконы шлют сводки своего поля в mtr.kan.field; центр складывает их в одно
// поле и отдаёт через GET /api/v3/kan/field.

import (
	"encoding/json"
	"math"
	"net/http"
	"sort"
	"sync"
	"time"
)

type KanMemberField struct {
	Dept       string           `json:"dept"`
	Nodes      int              `json:"nodes"`
	Colonies   int              `json:"colonies"`
	Population int              `json:"population"`
	File       string           `json:"file"`
	Built      string           `json:"built"`
	Top        []map[string]any `json:"top"`
	Updated    string           `json:"updated"`
}

var (
	kanFieldMu      sync.RWMutex
	kanFieldMembers = map[string]KanMemberField{}
	kanHarmonyHist  = map[string][]int{}
	kanSpikeState   = map[string]bool{}
)

// applyKanField принимает сводку поля от копии (из шины или прямого объявления).
func applyKanField(from string, payload any) {
	raw, err := json.Marshal(payload)
	if err != nil {
		return
	}
	var in struct {
		Dept string `json:"dept"`
		Kan  struct {
			Nodes      int              `json:"nodes"`
			Colonies   int              `json:"colonies"`
			Population int              `json:"population"`
			File       string           `json:"file"`
			Built      string           `json:"built"`
			Top        []map[string]any `json:"top"`
		} `json:"kan"`
	}
	if json.Unmarshal(raw, &in) != nil {
		return
	}
	dept := in.Dept
	if dept == "" {
		dept = from
	}
	if dept == "" || in.Kan.Nodes == 0 {
		return
	}
	f := KanMemberField{
		Dept: dept, Nodes: in.Kan.Nodes, Colonies: in.Kan.Colonies,
		Population: in.Kan.Population, File: in.Kan.File, Built: in.Kan.Built,
		Top: in.Kan.Top, Updated: time.Now().Format("15:04:05"),
	}
	kanFieldMu.Lock()
	kanFieldMembers[dept] = f
	kanFieldMu.Unlock()
}

// hubKanField — собственное поле основного отдела (координатора).
func hubKanField() KanMemberField {
	kanSpace.mu.RLock()
	cols := append([]KanColony(nil), kanSpace.colonies...)
	built := kanSpace.built
	kanSpace.mu.RUnlock()
	total := 0
	for _, c := range cols {
		total += c.Population
	}
	sort.Slice(cols, func(i, j int) bool { return cols[i].Population > cols[j].Population })
	top := make([]map[string]any, 0, 5)
	for i, c := range cols {
		if i >= 5 {
			break
		}
		top = append(top, map[string]any{"id": c.ID, "object": c.Object, "pop": c.Population, "size": c.Size})
	}
	bt := ""
	if !built.IsZero() {
		bt = built.Format("15:04:05")
	}
	return KanMemberField{
		Dept: "main_hub", Nodes: KanNodes, Colonies: len(cols),
		Population: total, File: KanFile, Built: bt, Top: top,
		Updated: time.Now().Format("15:04:05"),
	}
}

// kanFieldSnapshot складывает поля всех копий в одно поле общей синергии.
func kanFieldSnapshot() map[string]any {
	kanFieldMu.RLock()
	mems := make([]KanMemberField, 0, len(kanFieldMembers)+1)
	for _, m := range kanFieldMembers {
		mems = append(mems, m)
	}
	kanFieldMu.RUnlock()
	mems = append(mems, hubKanField())
	sort.Slice(mems, func(i, j int) bool { return mems[i].Dept < mems[j].Dept })

	nodesTotal, population, colonies := 0, 0, 0
	perDept := make([]map[string]any, 0, len(mems))
	byObject := map[string]*struct {
		Depts []string
		Pop   int
	}{}

	for _, m := range mems {
		nodesTotal += m.Nodes
		population += m.Population
		colonies += m.Colonies
		perDept = append(perDept, map[string]any{
			"dept": m.Dept, "nodes": m.Nodes, "colonies": m.Colonies,
			"population": m.Population, "updated": m.Updated, "built": m.Built,
		})
		for _, t := range m.Top {
			obj, _ := t["object"].(string)
			if obj == "" {
				continue
			}
			pop := 0
			if v, ok := t["pop"].(float64); ok {
				pop = int(v)
			} else if v, ok := t["pop"].(int); ok {
				pop = v
			}
			e := byObject[obj]
			if e == nil {
				e = &struct {
					Depts []string
					Pop   int
				}{}
				byObject[obj] = e
			}
			seen := false
			for _, d := range e.Depts {
				if d == m.Dept {
					seen = true
				}
			}
			if !seen {
				e.Depts = append(e.Depts, m.Dept)
			}
			e.Pop += pop
		}
	}

	// Узлы пересечения — объекты, которые живут в колониях двух и более копий.
	intersections := make([]map[string]any, 0)
	for obj, e := range byObject {
		if len(e.Depts) < 2 {
			continue
		}
		intersections = append(intersections, map[string]any{
			"object": obj, "depts": e.Depts, "population": e.Pop,
		})
	}
	sort.Slice(intersections, func(i, j int) bool {
		return intersections[i]["population"].(int) > intersections[j]["population"].(int)
	})
	if len(intersections) > 20 {
		intersections = intersections[:20]
	}

	return map[string]any{
		"ok": true, "nodes_total": nodesTotal, "copies": len(mems),
		"colonies": colonies, "population": population,
		"waves": kanWavesCount(), "intersections": intersections,
		"members": perDept, "ts": time.Now().Format("15:04:05"),
	}
}

// startKanHarmonyLoop — наблюдатель «Силера»: следит за гармонией поля сверху.
func startKanHarmonyLoop() {
	go func() {
		time.Sleep(18 * time.Second)
		for {
			evalKanHarmony()
			time.Sleep(15 * time.Second)
		}
	}()
}

func evalKanHarmony() {
	snap := kanFieldSnapshot()
	mems, _ := snap["members"].([]map[string]any)
	if len(mems) < 2 {
		return
	}
	vals := make([]float64, 0, len(mems))
	byDept := map[string]float64{}
	for _, m := range mems {
		dept, _ := m["dept"].(string)
		pop := 0
		switch v := m["population"].(type) {
		case int:
			pop = v
		case float64:
			pop = int(v)
		}
		byDept[dept] = float64(pop)
		vals = append(vals, float64(pop))
	}
	mean, sd := 0.0, 0.0
	for _, v := range vals {
		mean += v
	}
	mean /= float64(len(vals))
	for _, v := range vals {
		sd += (v - mean) * (v - mean)
	}
	sd = math.Sqrt(sd / float64(len(vals)))
	cv := 0.0
	if mean > 0 {
		cv = sd / mean
	}

	kanFieldMu.Lock()
	spikes := make([]string, 0)
	for dept, v := range byDept {
		hist := append(kanHarmonyHist[dept], int(v))
		if len(hist) > 120 {
			hist = hist[len(hist)-120:]
		}
		kanHarmonyHist[dept] = hist
		// Всплеск: заметное отклонение от среднего поля и резкий скачок к прошлому.
		spike := sd > 0 && math.Abs(v-mean) > 2.5*sd && mean > 0 && math.Abs(v-mean)/mean > 0.25
		if prev, ok := kanSpikeState[dept]; !ok || prev != spike {
			kanSpikeState[dept] = spike
			if spike {
				spikes = append(spikes, dept)
			}
		}
	}
	kanFieldMu.Unlock()

	score := math.Max(0, math.Min(1, 1-cv))
	orgBus.Emit("silera", "field.harmony", map[string]any{
		"score": math.Round(score*1000) / 1000,
		"cv":    math.Round(cv*1000) / 1000,
		"mean":  math.Round(mean),
		"sd":    math.Round(sd),
		"mems":  len(mems),
		"total": snap["nodes_total"], "population": snap["population"],
	})
	for _, dept := range spikes {
		orgBus.Emit("silera", "field.spike", map[string]any{
			"dept": dept, "population": int(byDept[dept]),
			"mean": math.Round(mean), "sd": math.Round(sd),
		})
	}
}

func registerKanField(mux *http.ServeMux) {
	startKanHarmonyLoop()

	mux.HandleFunc("GET /api/v3/kan/field", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(kanFieldSnapshot())
	})

	mux.HandleFunc("POST /api/v3/kan/field", func(w http.ResponseWriter, r *http.Request) {
		var in struct {
			Dept string `json:"dept"`
			Kan  any    `json:"kan"`
		}
		_ = json.NewDecoder(r.Body).Decode(&in)
		applyKanField(in.Dept, in)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true})
	})
}
