package main

import (
	"encoding/binary"
	"encoding/csv"
	"encoding/json"
	"fmt"
	"log"
	"math"
	"net/http"
	"os"
	"sort"
	"strings"
	"sync"
	"time"

	cozo "github.com/cozodb/cozo-lib-go"
)

type Cozo4DEngine struct {
	mu        sync.RWMutex
	dbRunMu   sync.Mutex // CozoDB (sqlite) не терпит параллельных Run — сериализуем
	db        cozo.CozoDB
	ready     bool
	Enabled   bool
	Mode      string
	UraCount  int
	MeltCount int
	// UraSeen — предыдущее состояние «созрел/плавится» по узлам, чтобы
	// событие «УРА!» уходило только на переходе, а не каждый кадр.
	UraSeen map[string]bool
	Trail   map[string][][]float64
	LastErr string
}

var cozo4D = &Cozo4DEngine{
	Enabled: true,
	Mode:    "hybrid",
	Trail:   make(map[string][][]float64),
	UraSeen: make(map[string]bool),
}

func (e *Cozo4DEngine) runQ(q string, params map[string]any) (cozo.NamedRows, error) {
	if params == nil {
		params = map[string]any{}
	}
	e.dbRunMu.Lock()
	res, err := e.db.Run(q, params)
	e.dbRunMu.Unlock()
	if err != nil { e.LastErr = err.Error() }
	return res, err
}

func initCozo4DEngine() {
	cozo4D.mu.Lock()
	defer cozo4D.mu.Unlock()

	db, err := cozo.New("sqlite", hubPath("native_db/cozo_4d.db"), nil)
	if err != nil {
		log.Printf("[CozoDB 4D] open err: %v", err)
		return
	}
	cozo4D.db = db
	cozo4D.ready = true

	ddl := []string{
		`:create archetype { id: String, slot: Int => title: String, idx: Float, idy: Float, idz: Float, vec: <F32; 4> }`,
		`::hnsw create archetype:vec { dim: 4, m: 16, dtype: F32, fields: [vec], distance: Cosine, ef_construction: 64 }`,
		`:create node_slot { node_id: String, slot: Int, valid: Validity => ns: String, title: String, prop_ok: Bool, vec: <F32; 4> }`,
		`:create graph_edge { src: String, dst: String => coupling: Float }`,
		`:create node_vec { node_id: String => ns: String, title: String, vec: <F32; 4> }`,
		`::hnsw create node_vec:hnsw_idx { dim: 4, m: 16, dtype: F32, fields: [vec], distance: Cosine, ef_construction: 64 }`,
	}
	// DDL идемпотентен по смыслу: relations и HNSW создаются один раз.
	// При повторном старте CozoDB отвечает stored_relation_conflict — это не
	// ошибка работы, поэтому не засоряем LastErr и не пугаем оператора.
	for _, q := range ddl {
		prev := cozo4D.LastErr
		_, _ = cozo4D.runQ(q, nil)
		cozo4D.LastErr = prev
	}

	_, _ = cozo4D.runQ(`
		?[id, slot, title, idx, idy, idz, vec] <- [
			['tetra_node', 0, 'Тетраэдр Узла Варанаси', 0.0, 0.34, 0.0, vec([1.0, 0.2, 0.1, 0.9])],
			['tetra_node', 1, 'Тетраэдр Узла Варанаси', -0.30, -0.18, 0.20, vec([1.0, 0.2, 0.1, 0.9])],
			['tetra_node', 2, 'Тетраэдр Узла Варанаси', 0.30, -0.18, 0.20, vec([1.0, 0.2, 0.1, 0.9])],
			['tetra_node', 3, 'Тетраэдр Узла Варанаси', 0.0, -0.18, -0.34, vec([1.0, 0.2, 0.1, 0.9])],
			['diamond_symbiosis', 0, 'Октаэдр Симбиоза KAN', 0.0, 0.36, 0.0, vec([0.2, 0.95, 0.85, 0.3])],
			['diamond_symbiosis', 1, 'Октаэдр Симбиоза KAN', -0.32, 0.0, 0.0, vec([0.2, 0.95, 0.85, 0.3])],
			['diamond_symbiosis', 2, 'Октаэдр Симбиоза KAN', 0.32, 0.0, 0.0, vec([0.2, 0.95, 0.85, 0.3])],
			['diamond_symbiosis', 3, 'Октаэдр Симбиоза KAN', 0.0, -0.36, 0.0, vec([0.2, 0.95, 0.85, 0.3])]
		]
		:put archetype { id, slot => title, idx, idy, idz, vec }
	`, nil)

	_, _ = cozo4D.runQ(`
		?[node_id, slot, valid, ns, title, prop_ok, vec] <- [
			['demo_A', 0, 'ASSERT', 'amber/society', 'Эталон-Якорь А', true, vec([0.98, 0.21, 0.11, 0.89])],
			['demo_A', 1, 'ASSERT', 'amber/society', 'Эталон-Якорь А', true, vec([0.98, 0.21, 0.11, 0.89])],
			['demo_A', 2, 'ASSERT', 'amber/society', 'Эталон-Якорь А', true, vec([0.98, 0.21, 0.11, 0.89])],
			['demo_A', 3, 'ASSERT', 'amber/society', 'Эталон-Якорь А', true, vec([0.98, 0.21, 0.11, 0.89])],
			['demo_B', 0, 'ASSERT', 'polyana_2/base', 'Созревающий Узел Б', true, vec([0.93, 0.24, 0.14, 0.86])],
			['demo_B', 1, 'ASSERT', 'polyana_2/base', 'Созревающий Узел Б', true, vec([0.93, 0.24, 0.14, 0.86])],
			['demo_B', 2, 'ASSERT', 'polyana_2/base', 'Созревающий Узел Б', false, vec([0.93, 0.24, 0.14, 0.86])],
			['demo_B', 3, 'ASSERT', 'polyana_2/base', 'Созревающий Узел Б', true, vec([0.93, 0.24, 0.14, 0.86])]
		]
		:put node_slot { node_id, slot, valid => ns, title, prop_ok, vec }
	`, nil)

	_, _ = cozo4D.runQ(`?[src, dst, coupling] <- [['demo_A', 'demo_B', 0.55]] :put graph_edge { src, dst => coupling }`, nil)
	log.Println("[CozoDB 4D] База native_db/cozo_4d.db готова")
}

func syncCoreDBToCozo() {
	if cozo4D.Mode == "demo" {
		return
	}
	var rowsData [][]any
	coreDB.mu.RLock()
	for ns, tables := range coreDB.Spaces {
		for tbl, rows := range tables {
			if tbl != "symbiosis" && tbl != "plan_task" && tbl != "thought_node" && tbl != "drakon" {
				continue
			}
			cnt := 0
			for id, props := range rows {
				if cnt >= 2 {
					break
				}
				cnt++
				title := id
				if v, ok := props["title"].(string); ok && v != "" {
					title = v
				} else if v, ok := props["name"].(string); ok && v != "" {
					title = v
				}
				s0 := len(strings.TrimSpace(title)) > 1
				s1 := len(props) >= 2
				s2 := tbl == "symbiosis" || tbl == "drakon" || tbl == "drakon_schemes" || props["drakon"] != nil
				s3 := props["status"] != nil || props["role"] != nil || len(props) >= 3
				slots := []bool{s0, s1, s2, s3}
				vec := semanticVec4D(title, id)
				nid := "live:" + ns + ":" + tbl + ":" + id
				for s := 0; s < 4; s++ {
					rowsData = append(rowsData, []any{nid, s, "ASSERT", ns, title, slots[s], vec})
				}
			}
		}
	}
	coreDB.mu.RUnlock()
	if len(rowsData) > 0 {
		_, _ = cozo4D.runQ(`?[node_id, slot, valid, ns, title, prop_ok, vec] <- $rows :put node_slot { node_id, slot, valid => ns, title, prop_ok, vec }`, map[string]any{"rows": rowsData})
	}
}

func rowStr(r []any, i int) string {
	if i >= 0 && i < len(r) {
		if v, ok := r[i].(string); ok {
			return v
		}
	}
	return ""
}
func rowF64(r []any, i int) float64 {
	if i >= 0 && i < len(r) {
		if v, ok := r[i].(float64); ok {
			return v
		}
	}
	return 0
}
func rowBool(r []any, i int) bool {
	if i >= 0 && i < len(r) {
		if v, ok := r[i].(bool); ok {
			return v
		}
	}
	return false
}

// Кадр 4D-плоскости стоит ~4.6 с (HNSW + PageRank). UI просит его на каждое
// обновление, поэтому кэшируем на 2 с и не считаем параллельно.
var (
	cozoCalcMu      sync.Mutex // один расчёт кадра за раз (Trail, счётчики)
	cozoFrameMu     sync.Mutex
	cozoFrameAt     time.Time
	cozoFrameFloats []float32
	cozoFrameMeta   []map[string]any
)

// startCozoFrameLoop считает кадр в фоне. Раньше каждый запрос UI запускал
// тяжёлый HNSW+PageRank и запирал CozoDB; теперь UI читает готовый кадр.
func startCozoFrameLoop() {
	go func() {
		time.Sleep(3 * time.Second)
		for {
			f, m := buildCozo4DBinaryFrameRaw()
			cozoFrameMu.Lock()
			cozoFrameFloats, cozoFrameMeta, cozoFrameAt = f, m, time.Now()
			cozoFrameMu.Unlock()
			time.Sleep(5 * time.Second)
		}
	}()
}

func buildCozo4DBinaryFrame() ([]float32, []map[string]any) {
	cozoFrameMu.Lock()
	f, m := cozoFrameFloats, cozoFrameMeta
	cozoFrameMu.Unlock()
	if f != nil {
		return f, m
	}
	// Первый запрос до готовности фона — считаем один раз синхронно.
	f, m = buildCozo4DBinaryFrameRaw()
	cozoFrameMu.Lock()
	cozoFrameFloats, cozoFrameMeta, cozoFrameAt = f, m, time.Now()
	cozoFrameMu.Unlock()
	return f, m
}

func buildCozo4DBinaryFrameRaw() ([]float32, []map[string]any) {
	cozoCalcMu.Lock()
	defer cozoCalcMu.Unlock()
	if !cozo4D.ready || !cozo4D.Enabled {
		return nil, nil
	}
	syncCoreDBToCozo()

	q := `
		node_vec[node_id, vec] := *node_slot{node_id, slot: 0, vec @ 'NOW'}
		best_arch[node_id, arch_id] := node_vec[node_id, qv],
			~archetype:vec{ id: arch_id, slot | query: qv, k: 1, ef: 16, filter: slot == 0 }

		slot_ok_num[node_id, slot, ok_num] :=
			*node_slot{node_id, slot, prop_ok @ 'NOW'},
			ok_num = if(prop_ok, 1.0, 0.0)

		base_health[node_id, mean(ok_num)] := slot_ok_num[node_id, _, ok_num]

		gravity[node_id, h] := base_health[node_id, h]
		gravity[dst, next_h] :=
			gravity[src, src_h],
			*graph_edge{src, dst, coupling},
			base_health[dst, bh],
			next_h = bh + coupling * (src_h - 0.65) * 0.45

		eff_health[node_id, min(h)] := gravity[node_id, h]

		?[node_id, slot, ns, title, arch_title, idx, idy, idz, prop_ok, health] :=
			best_arch[node_id, arch_id],
			*archetype{id: arch_id, slot, title: arch_title, idx, idy, idz},
			*node_slot{node_id, slot, ns, title, prop_ok @ 'NOW'},
			eff_health[node_id, health]
		:order node_id, slot
	`
	res, err := cozo4D.runQ(q, nil)
	if err != nil {
		return nil, nil
	}

	type slotItem struct {
		ns, title, archTitle string
		idx, idy, idz        float64
		propOK               bool
		health               float64
	}
	grouped := make(map[string][]slotItem)
	for _, r := range res.Rows {
		nid := rowStr(r, 0)
		if cozo4D.Mode == "live" && strings.HasPrefix(nid, "demo_") {
			continue
		}
		if cozo4D.Mode == "demo" && !strings.HasPrefix(nid, "demo_") {
			continue
		}
		ns := rowStr(r, 2)
		title := rowStr(r, 3)
		archTitle := rowStr(r, 4)
		idx := rowF64(r, 5)
		idy := rowF64(r, 6)
		idz := rowF64(r, 7)
		propOK := rowBool(r, 8)
		health := rowF64(r, 9)
		grouped[nid] = append(grouped[nid], slotItem{ns, title, archTitle, idx, idy, idz, propOK, health})
	}

	keys := make([]string, 0, len(grouped))
	for k := range grouped {
		keys = append(keys, k)
	}
	sort.Strings(keys)

	t := float64(time.Now().UnixNano()) / 1e9
	floats := make([]float32, 0, len(keys)*44)
	meta := make([]map[string]any, 0, len(keys))
	uraTotal, meltTotal := 0, 0
	total := len(keys)

	for idxNode, nid := range keys {
		slots := grouped[nid]
		if len(slots) < 4 {
			continue
		}
		ang := float64(idxNode) * 2.0 * math.Pi / math.Max(1.0, float64(total))
		rad := 0.72
		if total == 1 {
			rad = 0.0
		}
		cx, cy, cz := math.Cos(ang)*rad, 0.18, math.Sin(ang)*rad
		curCoords := make([]float64, 0, 12)
		maxDelta := 0.0

		for s := 0; s < 4; s++ {
			sl := slots[s]
			ix, iy, iz := cx+sl.idx, cy+sl.idy, cz+sl.idz
			var rx, ry, rz float64
			if sl.propOK && sl.health >= 0.88 {
				rx, ry, rz = ix, iy, iz
			} else {
				melt := (1.0 - math.Min(1.0, math.Max(0.0, sl.health))) * 0.34
				if !sl.propOK {
					melt += 0.22
				}
				ph := t*2.6 + float64(idxNode*4+s)*0.9
				rx = ix + math.Sin(ph)*0.09*melt
				ry = iy - 0.28*melt + math.Cos(ph*0.8)*0.05*melt
				rz = iz + math.Cos(ph)*0.09*melt
			}
			curCoords = append(curCoords, rx, ry, rz)
			tx, ty, tz := rx, ry+0.04, rz
			if tr := cozo4D.Trail[nid]; len(tr) > 0 {
				prev := tr[len(tr)-1]
				if len(prev) >= (s+1)*3 { tx, ty, tz = prev[s*3], prev[s*3+1], prev[s*3+2] }
			}
			dx, dy, dz := rx-ix, ry-iy, rz-iz
			delta := math.Sqrt(dx*dx + dy*dy + dz*dz)
			if delta > maxDelta {
				maxDelta = delta
			}
			floats = append(floats,
				float32(idxNode*4+s),
				float32(rx), float32(ry), float32(rz),
				float32(ix), float32(iy), float32(iz),
				float32(tx), float32(ty), float32(tz),
				float32(delta),
			)
		}
		cozo4D.Trail[nid] = append(cozo4D.Trail[nid], curCoords)
		if len(cozo4D.Trail[nid]) > 6 {
			cozo4D.Trail[nid] = cozo4D.Trail[nid][1:]
		}
		isUra := maxDelta < 0.015
		if isUra {
			uraTotal++
		} else {
			meltTotal++
		}
		// «УРА!» — событие перехода: наличие совпало с эталоном Cozo.
		prev, seen := cozo4D.UraSeen[nid]
		if isUra && (!seen || !prev) {
			orgBus.Emit("cozo4d", "ura.achieved", map[string]any{
				"node": nid, "title": slots[0].title, "archetype": slots[0].archTitle,
				"delta": math.Round(maxDelta*1000) / 1000, "ns": slots[0].ns,
			})
		} else if seen && prev && !isUra {
			orgBus.Emit("cozo4d", "ura.melt", map[string]any{
				"node": nid, "title": slots[0].title,
				"delta": math.Round(maxDelta*1000) / 1000,
			})
		}
		cozo4D.UraSeen[nid] = isUra
		meta = append(meta, map[string]any{
			"id": nid, "ns": slots[0].ns, "title": slots[0].title,
			"archetype": slots[0].archTitle, "max_delta": math.Round(maxDelta*1000) / 1000, "ura": isUra,
		})
	}
	// Мост в OpenObserve: сообщаем только об изменении состояния плоскости,
	// иначе поток засорится повторами на каждый кадр shapes.bin.
	if cozo4D.UraCount != uraTotal || cozo4D.MeltCount != meltTotal {
		recordObserve("gokan_4d", "INFO", fmt.Sprintf("CozoDB 4D: созрело %d, плавится %d (всего %d)", uraTotal, meltTotal, len(meta)), 0)
	}
	cozo4D.UraCount, cozo4D.MeltCount = uraTotal, meltTotal
	return floats, meta
}



func semanticVec4D(seed, fallbackID string) []float64 {
	q := strings.TrimSpace(seed)
	if q == "" {
		q = strings.TrimSpace(fallbackID)
	}
	if q == "" {
		return []float64{0.05, 0.05, 0.05, 0.05}
	}
	c := compute4DCoord(q)
	nx := (c.X/1000.0 + 1.0) * 0.5
	ny := (c.Y/1000.0 + 1.0) * 0.5
	nz := (c.Z/1000.0 + 1.0) * 0.5
	nk := float64(c.KanNode%1000) / 1000.0
	if nx < 0.05 { nx = 0.05 }
	if ny < 0.05 { ny = 0.05 }
	if nz < 0.05 { nz = 0.05 }
	if nk < 0.05 { nk = 0.05 }
	return []float64{nx, ny, nz, nk}
}

func csvCol(r []string, i int) string {
	if i >= 0 && i < len(r) {
		return r[i]
	}
	return ""
}

func loadTractorProjectToCozo() {
	f, err := os.Open(hubPath("workshops/tractor_bom/bom_parts.csv"))
	if err != nil {
		return
	}
	defer f.Close()
	r := csv.NewReader(f)
	r.Comma = ';'
	rows, err := r.ReadAll()
	if err != nil || len(rows) < 2 {
		return
	}
	_, _ = cozo4D.runQ(`?[node_id, slot, valid] := *node_slot{node_id, slot, valid} :rm node_slot { node_id, slot, valid }`, nil)
	_, _ = cozo4D.runQ(`?[src, dst] := *graph_edge{src, dst} :rm graph_edge { src, dst }`, nil)

	var slotRows [][]any
	var edgeRows [][]any
	coreDB.mu.Lock()
	if coreDB.Spaces["polyana_2/base"] == nil {
		coreDB.Spaces["polyana_2/base"] = make(map[string]map[string]map[string]any)
	}
	if coreDB.Spaces["polyana_2/base"]["drakon_schemes"] == nil {
		coreDB.Spaces["polyana_2/base"]["drakon_schemes"] = make(map[string]map[string]any)
	}
	for i := 1; i < len(rows); i++ {
		rec := rows[i]
		if len(rec) < 10 {
			continue
		}
		id, parent, stepNo, title, mat := csvCol(rec, 0), csvCol(rec, 1), csvCol(rec, 2), csvCol(rec, 3), csvCol(rec, 4)
		label := "Шаг " + stepNo + ": " + title + " [" + mat + "]"
		vec := semanticVec4D(label, id)
		okAll := csvCol(rec, 9) == "1"
		for sl := 0; sl < 4; sl++ {
			slotRows = append(slotRows, []any{id, sl, "ASSERT", "drakon/step_" + stepNo, label, !(sl == 2 && !okAll), vec})
		}
		if parent != "" {
			edgeRows = append(edgeRows, []any{id, parent, 0.58})
		}
		coreDB.Spaces["polyana_2/base"]["drakon_schemes"][id] = map[string]any{
			"title": label, "step": stepNo, "where": csvCol(rec, 6), "how": csvCol(rec, 7), "why": csvCol(rec, 8), "ok": okAll,
		}
	}
	coreDB.mu.Unlock()

	if len(slotRows) > 0 {
		_, _ = cozo4D.runQ(`?[node_id, slot, valid, ns, title, prop_ok, vec] <- $rows :put node_slot { node_id, slot, valid => ns, title, prop_ok, vec }`, map[string]any{"rows": slotRows})
	}
	if len(edgeRows) > 0 {
		_, _ = cozo4D.runQ(`?[src, dst, coupling] <- $edges :put graph_edge { src, dst => coupling }`, map[string]any{"edges": edgeRows})
	}
	if sch, ok := loadWholeSchema(hubPath("workshops/drakon_flow/tractor_polyana_whole.json")); ok && drakonEng != nil {
		drakonEng.mu.Lock()
		drakonEng.schema = sch
		drakonEng.mu.Unlock()
	}
}

func registerCozo4DShapes(mux *http.ServeMux) {
	initCozo4DEngine()
	startCozoFrameLoop()
	mux.HandleFunc("GET /api/world4d/shapes/canon", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		http.ServeFile(w, r, hubPath("workshops/tractor_bom/drakon_assembly_canon.json"))
	})
	mux.HandleFunc("GET /api/world4d/hnsw-graph", func(w http.ResponseWriter, r *http.Request) {
		cozo4D.mu.Lock()
		_, _ = cozo4D.runQ(`
			?[node_id, ns, title, vec] := *node_slot{node_id, slot: 0, ns, title, vec @ 'NOW'}
			:put node_vec { node_id => ns, title, vec }
		`, nil)
		hnswRes, _ := cozo4D.runQ(`
			?[src, dst, dist] := *node_vec:hnsw_idx{layer: 0, fr_node_id: src, to_node_id: dst, dist}, src != dst, dist < 0.6
			:limit 80
		`, nil)
		edgeRes, _ := cozo4D.runQ(`
			?[src, dst, coupling] := *graph_edge{src, dst, coupling}
		`, nil)
		prRes, _ := cozo4D.runQ(`
			all_e[a, b] := *graph_edge{src: a, dst: b}
			all_e[a, b] := *node_vec:hnsw_idx{layer: 0, fr_node_id: a, to_node_id: b, dist}, a != b, dist < 0.6
			?[node, score] <~ PageRank(all_e[])
		`, nil)
		cozo4D.mu.Unlock()

		var hnswEdges []map[string]any
		for _, row := range hnswRes.Rows {
			hnswEdges = append(hnswEdges, map[string]any{"src": rowStr(row, 0), "dst": rowStr(row, 1), "dist": math.Round(rowF64(row, 2)*1000) / 1000, "kind": "hnsw"})
		}
		var structEdges []map[string]any
		for _, row := range edgeRes.Rows {
			structEdges = append(structEdges, map[string]any{"src": rowStr(row, 0), "dst": rowStr(row, 1), "w": rowF64(row, 2), "kind": "assembly"})
		}
		scores := map[string]float64{}
		for _, row := range prRes.Rows {
			scores[rowStr(row, 0)] = math.Round(rowF64(row, 1)*10000) / 10000
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "hnsw_edges": hnswEdges, "assembly_edges": structEdges, "pagerank": scores})
	})
	mux.HandleFunc("GET /api/world4d/shapes.bin", func(w http.ResponseWriter, r *http.Request) {
		floats, _ := buildCozo4DBinaryFrame()
		w.Header().Set("Content-Type", "application/octet-stream")
		w.Header().Set("Cache-Control", "no-store")
		_ = binary.Write(w, binary.LittleEndian, floats)
	})
	mux.HandleFunc("GET /api/world4d/shapes/state", func(w http.ResponseWriter, r *http.Request) {
		_, meta := buildCozo4DBinaryFrame()
		cozo4D.mu.RLock()
		resp := map[string]any{
			"ok": true, "engine": "CozoDB v0.7.5 (HNSW+Datalog+Validity)",
			"enabled": cozo4D.Enabled, "mode": cozo4D.Mode,
			"ura_count": cozo4D.UraCount, "melt_count": cozo4D.MeltCount, "nodes": meta, "last_err": cozo4D.LastErr,
		}
		cozo4D.mu.RUnlock()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(resp)
	})
	mux.HandleFunc("POST /api/world4d/shapes/action", func(w http.ResponseWriter, r *http.Request) {
		var req struct {
			Action string `json:"action"`
			NodeID string `json:"node_id"`
			Slot   int    `json:"slot"`
			Value  bool   `json:"value"`
			Mode   string `json:"mode"`
		}
		_ = json.NewDecoder(r.Body).Decode(&req)
		cozo4D.mu.Lock()
		switch req.Action {
		case "toggle":
			cozo4D.Enabled = !cozo4D.Enabled
		case "set_mode":
			if req.Mode == "hybrid" || req.Mode == "live" || req.Mode == "demo" {
				cozo4D.Mode = req.Mode
			}
		case "set_slot":
			q := fmt.Sprintf(`
				?[node_id, slot, valid, ns, title, prop_ok, vec] :=
					*node_slot{node_id: '%s', slot: %d, ns, title, vec @ 'NOW'},
					node_id = '%s', slot = %d, valid = 'ASSERT', prop_ok = %v
				:put node_slot { node_id, slot, valid => ns, title, prop_ok, vec }
			`, req.NodeID, req.Slot, req.NodeID, req.Slot, req.Value)
			_, _ = cozo4D.runQ(q, nil)
		case "load_tractor":
			loadTractorProjectToCozo()
		case "heal_tractor_gear":
			_, _ = cozo4D.runQ(`?[node_id, slot, valid, ns, title, prop_ok, vec] <- [['tr_07_gear_low', 2, 'ASSERT', 'drakon/step_6', 'Шаг 6: Шестерня понижающей КПП (пашня 2.4 км/ч) [Сталь 20ХН3А]', true, vec([0.94, 0.22, 0.12, 0.88])]] :put node_slot { node_id, slot, valid => ns, title, prop_ok, vec }`, nil)
		case "shift_archetype":
			_, _ = cozo4D.runQ(`
				?[node_id, slot, valid, ns, title, prop_ok, vec] :=
					*node_slot{node_id: 'demo_B', slot, ns, title, prop_ok, vec: old_v @ 'NOW'},
					node_id = 'demo_B', valid = 'ASSERT',
					vec = if(get(old_v, 0) > 0.5, vec([0.22, 0.94, 0.84, 0.31]), vec([0.95, 0.22, 0.12, 0.88]))
				:put node_slot { node_id, slot, valid => ns, title, prop_ok, vec }
			`, nil)
		}
		cozo4D.mu.Unlock()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "enabled": cozo4D.Enabled})
	})
}
