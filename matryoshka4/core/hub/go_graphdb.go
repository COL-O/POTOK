package main

import (
	"fmt"; "strings";
	"bufio"; "encoding/json"; "net/http"; "os"; "path/filepath"; "sync"; "time"
)

type GraphEdge struct {
	ID     string         `json:"id"`
	NS     string         `json:"ns"`
	In     string         `json:"in"`
	Kind   string         `json:"kind"`
	Out    string         `json:"out"`
	Weight float64        `json:"weight"`
	Hits   int            `json:"hits"`
	Props  map[string]any `json:"props,omitempty"`
	Ts     string         `json:"ts"`
}

type walEntry struct {
	Op    string         `json:"op"`
	NS    string         `json:"ns"`
	Table string         `json:"table,omitempty"`
	ID    string         `json:"id,omitempty"`
	Data  map[string]any `json:"data,omitempty"`
	Edge  *GraphEdge     `json:"edge,omitempty"`
}

type NativeDB struct {
	mu       sync.RWMutex
	Spaces   map[string]map[string]map[string]map[string]any `json:"spaces"`
	Edges    []GraphEdge                                     `json:"edges"`
	Vectors  map[string][]float32                            `json:"vectors,omitempty"`
	outIdx   map[string][]int
	inIdx    map[string][]int
	walOps   int
}

var coreDB = &NativeDB{
	Spaces: make(map[string]map[string]map[string]map[string]any),
	Edges:  make([]GraphEdge, 0, 512),
	outIdx: make(map[string][]int),
	inIdx:  make(map[string][]int),
}

func dbDir() string { return hubPath("native_db") }

func rebuildGraphIndexes() {
	coreDB.outIdx = make(map[string][]int)
	coreDB.inIdx = make(map[string][]int)
	for i, e := range coreDB.Edges {
		kOut := e.NS + "|" + e.In
		kIn := e.NS + "|" + e.Out
		coreDB.outIdx[kOut] = append(coreDB.outIdx[kOut], i)
		coreDB.inIdx[kIn] = append(coreDB.inIdx[kIn], i)
	}
}

func applyUpsertMem(ns, table, id string, data map[string]any) map[string]any {
	if ns == "" { ns = "amber/society" }
	if coreDB.Spaces[ns] == nil { coreDB.Spaces[ns] = make(map[string]map[string]map[string]any) }
	if coreDB.Spaces[ns][table] == nil { coreDB.Spaces[ns][table] = make(map[string]map[string]any) }
	if coreDB.Spaces[ns][table][id] == nil { coreDB.Spaces[ns][table][id] = make(map[string]any) }
	for k, v := range data { coreDB.Spaces[ns][table][id][k] = v }
	coreDB.Spaces[ns][table][id]["id"] = table + ":" + id
	coreDB.Spaces[ns][table][id]["updated_at"] = time.Now().Format(time.RFC3339)
	return coreDB.Spaces[ns][table][id]
}

func appendWAL(entry walEntry) {
	b, err := json.Marshal(entry)
	if err != nil { return }
	f, err := os.OpenFile(filepath.Join(dbDir(), "wal.ndjson"), os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0644)
	if err == nil {
		_, _ = f.Write(append(b, '\n'))
		_ = f.Sync()
		_ = f.Close()
	}
}

func compactSnapshot() {
	_ = os.MkdirAll(dbDir(), 0755)
	coreDB.mu.Lock()
	b, err := json.MarshalIndent(coreDB, "", "  ")
	if err == nil {
		tmp := filepath.Join(dbDir(), "snapshot.tmp")
		dst := filepath.Join(dbDir(), "snapshot.json")
		if os.WriteFile(tmp, b, 0644) == nil && os.Rename(tmp, dst) == nil {
			_ = os.WriteFile(filepath.Join(dbDir(), "wal.ndjson"), nil, 0644)
			coreDB.walOps = 0
		}
	}
	coreDB.mu.Unlock()
}

func loadNativeDB() {
	coreDB.mu.Lock()
	defer coreDB.mu.Unlock()
	if b, err := os.ReadFile(filepath.Join(dbDir(), "snapshot.json")); err == nil {
		_ = json.Unmarshal(b, coreDB)
	} else if bOld, err2 := os.ReadFile(filepath.Join(dbDir(), "varanasi_core.json")); err2 == nil {
		var old struct {
			Tables map[string]map[string]map[string]any `json:"tables"`
			Edges  []GraphEdge                          `json:"edges"`
		}
		if json.Unmarshal(bOld, &old) == nil {
			coreDB.Spaces["amber/society"] = old.Tables
			coreDB.Edges = old.Edges
		}
	}
	if f, err := os.Open(filepath.Join(dbDir(), "wal.ndjson")); err == nil {
		sc := bufio.NewScanner(f)
		for sc.Scan() {
			var w walEntry
			if json.Unmarshal(sc.Bytes(), &w) == nil {
				if w.Op == "upsert" { applyUpsertMem(w.NS, w.Table, w.ID, w.Data) }
				if w.Op == "delete" {
					if coreDB.Spaces[w.NS] != nil && coreDB.Spaces[w.NS][w.Table] != nil {
						delete(coreDB.Spaces[w.NS][w.Table], w.ID)
					}
				}
				if w.Op == "relate" && w.Edge != nil { coreDB.Edges = append(coreDB.Edges, *w.Edge) }
			}
		}
		_ = f.Close()
	}
	rebuildGraphIndexes()
}

func dbUpsertNS(ns, table, id string, data map[string]any) map[string]any {
	coreDB.mu.Lock()
	res := applyUpsertMem(ns, table, id, data)
	coreDB.walOps++
	needCompact := coreDB.walOps >= 5
	coreDB.mu.Unlock()
	appendWAL(walEntry{Op: "upsert", NS: ns, Table: table, ID: id, Data: res})
	if needCompact { go compactSnapshot() }
	return res
}

func registerNativeDB(mux *http.ServeMux) {
	loadNativeDB()
	compactSnapshot()
	recordObserve("db", "INFO", "Нативная Go-БД (WAL + Atomic Snapshot + O(1) Graph Index) активна", 1)

	mux.HandleFunc("GET /api/nativedb/stats", func(w http.ResponseWriter, r *http.Request) {
		coreDB.mu.RLock()
		spInfo := map[string]map[string]int{}
		for ns, tbls := range coreDB.Spaces {
			spInfo[ns] = map[string]int{}
			for t, recs := range tbls { spInfo[ns][t] = len(recs) }
		}
		ec := len(coreDB.Edges)
		coreDB.mu.RUnlock()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "engine": "Varanasi Native Go DB (WAL + Snapshot + O(1) Graph)", "spaces": spInfo, "edges_count": ec})
	})

	mux.HandleFunc("POST /api/nativedb/upsert", func(w http.ResponseWriter, r *http.Request) {
		var in struct {
			NS    string         `json:"ns"`
			Table string         `json:"table"`
			ID    string         `json:"id"`
			Data  map[string]any `json:"data"`
		}
		_ = json.NewDecoder(r.Body).Decode(&in)
		if in.Table == "" || in.ID == "" { http.Error(w, "table and id required", 400); return }
		rec := dbUpsertNS(in.NS, in.Table, in.ID, in.Data)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "record": rec})
	})

	mux.HandleFunc("GET /api/nativedb/graph", func(w http.ResponseWriter, r *http.Request) {
		ns := r.URL.Query().Get("ns")
		if ns == "" { ns = "amber/society" }
		node := r.URL.Query().Get("node")
		coreDB.mu.RLock()
		var outEdges, inEdges []GraphEdge
		for _, idx := range coreDB.outIdx[ns+"|"+node] { outEdges = append(outEdges, coreDB.Edges[idx]) }
		for _, idx := range coreDB.inIdx[ns+"|"+node] { inEdges = append(inEdges, coreDB.Edges[idx]) }
		coreDB.mu.RUnlock()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "ns": ns, "node": node, "out": outEdges, "in": inEdges})
	})
}

func dbRelateNS(ns, inNode, kind, outNode string, weight float64) GraphEdge {
	if ns == "" { ns = "amber/society" }
	coreDB.mu.Lock()
	for i := range coreDB.Edges {
		if coreDB.Edges[i].NS == ns && coreDB.Edges[i].In == inNode && coreDB.Edges[i].Kind == kind && coreDB.Edges[i].Out == outNode {
			coreDB.Edges[i].Hits++
			e := coreDB.Edges[i]
			coreDB.mu.Unlock()
			appendWAL(walEntry{Op: "relate", NS: ns, Edge: &e})
			return e
		}
	}
	e := GraphEdge{ID: fmt.Sprintf("edge:%d", time.Now().UnixNano()%10000000), NS: ns, In: inNode, Kind: kind, Out: outNode, Weight: weight, Hits: 1, Ts: time.Now().Format("15:04:05")}
	coreDB.Edges = append(coreDB.Edges, e)
	rebuildGraphIndexes()
	coreDB.mu.Unlock()
	appendWAL(walEntry{Op: "relate", NS: ns, Edge: &e})
	return e
}

// dbDeleteNS удаляет запись и фиксирует это в WAL.
func dbDeleteNS(ns, table, id string) {
	coreDB.mu.Lock()
	if coreDB.Spaces[ns] != nil && coreDB.Spaces[ns][table] != nil {
		delete(coreDB.Spaces[ns][table], id)
	}
	coreDB.walOps++
	need := coreDB.walOps >= 5
	coreDB.mu.Unlock()
	appendWAL(walEntry{Op: "delete", NS: ns, Table: table, ID: id})
	if need {
		go compactSnapshot()
	}
}

func dbGetTable(ns, tbl string) []map[string]any {
	if ns == "" { ns = "amber/society" }
	coreDB.mu.RLock()
	defer coreDB.mu.RUnlock()
	var out []map[string]any
	if coreDB.Spaces[ns] != nil && coreDB.Spaces[ns][tbl] != nil {
		for _, v := range coreDB.Spaces[ns][tbl] { out = append(out, v) }
	}
	return out
}


func (db *NativeDB) SpreadActivation(query string, boost bool) []map[string]any {
	seeds := db.SemanticSearch(query, 3)
	if len(seeds) == 0 { return nil }
	z := 0
	topSeed := seeds[z]

	if topSc, _ := topSeed["score"].(float64); topSc < 0.42 && len([]rune(query)) > 12 {
		newID := fmt.Sprintf("gokan_%d", time.Now().Unix()%100000)
		db.mu.Lock()
		if db.Spaces["amber/society"]["thought_node"] == nil {
			db.Spaces["amber/society"]["thought_node"] = make(map[string]map[string]any)
		}
		db.Spaces["amber/society"]["thought_node"][newID] = map[string]any{"title": "Новый узел gokan: " + query, "content": query, "heat": 0.9}
		db.mu.Unlock()
		if vec, _, err := tolmachGo.frida.Embed("search_document: " + query); err == nil && len(vec) == 312 {
			db.mu.Lock()
			db.Vectors["amber/society/thought_node:"+newID] = vec
			parentShort := strings.TrimPrefix(fmt.Sprintf("%v", topSeed["id"]), "amber/society/")
			db.Edges = append(db.Edges, GraphEdge{ID: fmt.Sprintf("e_%d", time.Now().UnixNano()), NS: "amber/society", In: "thought_node:" + newID, Kind: "resonates", Out: parentShort, Weight: 0.85, Hits: 1, Ts: time.Now().Format(time.RFC3339)})
			db.mu.Unlock()
		}
	}

	type waveNode struct { ID, Title string; Energy float64; Depth int }
	visited := make(map[string]float64)
	titles := make(map[string]string)
	var queue []waveNode
	for _, s := range seeds {
		id := fmt.Sprintf("%v", s["id"])
		sc, _ := s["score"].(float64)
		e := 0.5 + 0.5*sc
		visited[id] = e
		titles[id] = fmt.Sprintf("%v", s["title"])
		queue = append(queue, waveNode{ID: id, Title: titles[id], Energy: e, Depth: 0})
	}

	db.mu.Lock()
	for len(queue) > 0 {
		cur := queue[z]
		queue = queue[1:]
		if cur.Depth >= 3 || cur.Energy < 0.25 { continue }
		shortID := strings.TrimPrefix(cur.ID, "amber/society/")
		shortID = strings.TrimPrefix(shortID, "planning/core/")

		for i := range db.Edges {
			ed := &db.Edges[i]
			if ed.In != shortID && ed.In != cur.ID { continue }
			if ed.Kind == "blocks" || ed.Kind == "irrelevant" { continue }
			w := ed.Weight; if w <= 0 { w = 0.85 }
			eNext := cur.Energy * w * 0.65
			if ed.Kind == "supports" || ed.Kind == "resonates" || ed.Kind == "определяет_законы" { eNext *= 1.15 }
			if eNext < 0.25 { continue }
			target := ed.Out
			if prev, seen := visited[target]; !seen || eNext > prev {
				visited[target] = eNext
				titles[target] = target + " [" + ed.Kind + "]"
				if boost {
					ed.Hits++
					if ed.Weight < 1.5 { ed.Weight = float64(int((ed.Weight+0.05)*100)) / 100.0 }
				}
				queue = append(queue, waveNode{ID: target, Title: titles[target], Energy: eNext, Depth: cur.Depth + 1})
			}
		}
	}
	db.mu.Unlock()
	if boost { compactSnapshot() }

	var res []map[string]any
	for id, e := range visited {
		res = append(res, map[string]any{"id": id, "title": titles[id], "energy": float64(int(e*1000)) / 1000.0, "voice_ready": e > 0.6})
	}
	for i := 0; i < len(res); i++ {
		for j := i + 1; j < len(res); j++ {
			if res[j]["energy"].(float64) > res[i]["energy"].(float64) { res[i], res[j] = res[j], res[i] }
		}
	}
	return res
}

var extraDBOnce sync.Once

func registerNativeDBExtra(mux *http.ServeMux) {
	extraDBOnce.Do(func() {
		mux.HandleFunc("POST /api/kan/gokan_wave", func(w http.ResponseWriter, r *http.Request) {
			var in struct {
				Query string `json:"query"`
				Boost bool   `json:"boost"`
			}
			_ = json.NewDecoder(r.Body).Decode(&in)
			t0 := time.Now()
			nodes := coreDB.SpreadActivation(in.Query, in.Boost)
			w.Header().Set("Content-Type", "application/json; charset=utf-8")
			_ = json.NewEncoder(w).Encode(map[string]any{
				"ok":         true,
				"algorithm":  "GoKAN SpreadingActivation (Decay=0.65, Threshold=0.25, Hebb=+0.05, SileroGate=0.60)",
				"latency_ms": time.Since(t0).Milliseconds(),
				"activated":  nodes,
			})
		})
	})
}

// strField возвращает первое непустое строковое поле записи.
func strField(rec map[string]any, fields ...string) string {
	for _, f := range fields {
		if v, ok := rec[f].(string); ok {
			v = strings.TrimSpace(v)
			if v != "" && !strings.Contains(v, "<nil>") {
				return v
			}
		}
	}
	return ""
}

// cardText собирает осмысленный текст карточки без служебных "<nil>".
func cardText(rec map[string]any) string {
	var parts []string
	for _, f := range []string{"title", "name", "news", "content", "desc", "text", "skills", "sticky_note", "core_credo", "geometry", "role"} {
		if v := strField(rec, f); v != "" {
			parts = append(parts, v)
		}
	}
	return strings.Join(parts, " ")
}

func (db *NativeDB) IndexAllVectors() int { return db.indexVectors(false) }

// ReindexAllVectors — полная переиндексация (включая уже посчитанные векторы).
// Нужна после правок сборки текста: старые векторы могли содержать мусор <nil>.
func (db *NativeDB) ReindexAllVectors() int { return db.indexVectors(true) }

func (db *NativeDB) indexVectors(force bool) int {
	if !tolmachGo.ready {
		return 0
	}
	db.mu.Lock()
	if db.Vectors == nil {
		db.Vectors = make(map[string][]float32)
	}
	type item struct{ key, text string }
	var todo []item
	for ns, tables := range db.Spaces {
		for tbl, rows := range tables {
			for id, rec := range rows {
				k := ns + "/" + tbl + ":" + id
				if force || len(db.Vectors[k]) != 312 {
					// Собираем только реальные строковые поля: раньше Sprintf писал
					// "<nil>" в текст карточки, и поиск смыслов отбрасывал всё.
					txt := cardText(rec)
					if txt != "" {
						todo = append(todo, item{k, txt})
					}
				}
			}
		}
	}
	db.mu.Unlock()
	count := 0
	for _, it := range todo {
		r := []rune(it.text)
		var vec []float32
		var err error
		if len(r) > 480 {
			if len(r) > 2000 {
				it.text = string(r[:2000])
			}
			vec, _, err = tolmachGo.turbo.Embed(it.text)
		} else {
			vec, _, err = tolmachGo.frida.Embed("search_document: " + it.text)
		}
		if err == nil && len(vec) == 312 {
			db.mu.Lock()
			db.Vectors[it.key] = vec
			db.mu.Unlock()
			count++
		}
	}
	return count
}

func (db *NativeDB) SemanticSearch(query string, topK int) []map[string]any {
	if !tolmachGo.ready {
		return nil
	}
	db.mu.RLock()
	vLen := len(db.Vectors)
	db.mu.RUnlock()
	if vLen < 50 {
		db.IndexAllVectors()
		compactSnapshot()
	}
	qVec, _, err := tolmachGo.frida.Embed("search_query: " + query)
	if err != nil {
		return nil
	}
	type hit struct {
		Key, Title, Text string
		Score            float64
	}
	// Производные таблицы (колонии, симбиоз) не участвуют в смысловом поиске:
	// это отражения объектов, а не сами объекты.
	derived := map[string]bool{"kan_colony": true, "symbiosis": true, "organism": true}
	var hits []hit
	db.mu.RLock()
	for ns, tables := range db.Spaces {
		for tbl, rows := range tables {
			if derived[tbl] {
				continue
			}
			for id, rec := range rows {
				k := ns + "/" + tbl + ":" + id
				if dVec, ok := db.Vectors[k]; ok && len(dVec) == 312 {
					title := strField(rec, "title", "name", "code")
					if title == "" {
						title = k
					}
					txt := cardText(rec)
					if txt == "" {
						continue
					}
					hits = append(hits, hit{Key: k, Title: title, Score: cosineSim312(qVec, dVec), Text: txt})
				}
			}
		}
	}
	db.mu.RUnlock()
	for i := 0; i < len(hits); i++ {
		for j := i + 1; j < len(hits); j++ {
			if hits[j].Score > hits[i].Score {
				hits[i], hits[j] = hits[j], hits[i]
			}
		}
	}
	if len(hits) > topK {
		hits = hits[:topK]
	}
	out := make([]map[string]any, 0, len(hits))
	for _, h := range hits {
		out = append(out, map[string]any{"id": h.Key, "title": h.Title, "score": float64(int(h.Score*10000)) / 10000.0, "text": h.Text})
	}
	return out
}
