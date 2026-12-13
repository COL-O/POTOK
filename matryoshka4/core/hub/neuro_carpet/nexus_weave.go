package neuro_carpet

import (
	"fmt"
	"log"
	"math"
	"os"
	"path/filepath"
	"sync"
	"time"

	cozo "github.com/cozodb/cozo-lib-go"
)

const (
	StreamERP      uint32 = 1 << 0
	StreamWorkshop uint32 = 1 << 1
	StreamVoice4D  uint32 = 1 << 2
	StreamSystem   uint32 = 1 << 3
	StreamDepts    uint32 = 1 << 4
)

type CozoSafeDB struct {
	mu   sync.Mutex
	db   cozo.CozoDB
	Name string
	Path string
	OK   bool
}

func openCozoSafe(name, path string) *CozoSafeDB {
	c := &CozoSafeDB{Name: name, Path: path}
	db, err := cozo.New("sqlite", path, nil)
	if err != nil {
		log.Printf("[NeuroCarpet:%s] open err: %v", name, err)
		return c
	}
	c.db = db
	c.OK = true
	return c
}

func (c *CozoSafeDB) Run(q string, params map[string]any) (cozo.NamedRows, error) {
	if !c.OK {
		return cozo.NamedRows{}, fmt.Errorf("db %s not ready", c.Name)
	}
	if params == nil {
		params = map[string]any{}
	}
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.db.Run(q, params)
}

type NexusPoint struct {
	ID         uint64     `json:"id"`
	Label      string     `json:"label"`
	X          float32    `json:"x"`
	Y          float32    `json:"y"`
	Z          float32    `json:"z"`
	W          float32    `json:"w"`
	StreamMask uint32     `json:"stream_mask"`
	Potential  float32    `json:"potential"`
	Threshold  float32    `json:"threshold"`
	Solidarity float32    `json:"solidarity"`
	Hits       uint64     `json:"hits"`
	Fires      uint64     `json:"fires"`
	LastHitMs  int64      `json:"last_hit_ms"`
	Liquid     CfCCell    `json:"-"`
	Pollen     HDCPollen  `json:"-"`
	Flower     *NCPFlower `json:"-"`
}

type NexusWeave struct {
	mu          sync.RWMutex
	SoilDB      *CozoSafeDB
	MyceliumDB  *CozoSafeDB
	DreamDB     *CozoSafeDB
	Points      map[uint64]*NexusPoint
	Edges       map[uint64][]*KanWavEdge
	Dopamine    float32
	Cortisol    float32
	TotalWaves  uint64
	TotalFires  uint64
	DreamCycles uint64
	RecentLog   []string
	OnDecision  func(pt *NexusPoint, score float32)
}

var GlobalCarpet *NexusWeave

func InitNexusWeave(baseDir string) *NexusWeave {
	dbDir := filepath.Join(baseDir, "native_db", "carpet")
	_ = os.MkdirAll(dbDir, 0755)

	nw := &NexusWeave{
		SoilDB:     openCozoSafe("soil", filepath.Join(dbDir, "cozo_soil.db")),
		MyceliumDB: openCozoSafe("mycelium", filepath.Join(dbDir, "cozo_mycelium.db")),
		DreamDB:    openCozoSafe("dream", filepath.Join(dbDir, "cozo_dream.db")),
		Points:     make(map[uint64]*NexusPoint, 40000),
		Edges:      make(map[uint64][]*KanWavEdge, 160000),
		Dopamine:   0.72,
		Cortisol:   0.18,
		RecentLog:  make([]string, 0, 64),
	}
	nw.initSchemas()
	nw.seedInitialMeadow()
	GlobalCarpet = nw
	log.Printf("[NeuroCarpet] Поставлен живой ковёр: 40 000 клеток + 3 базы CozoDB (Soil=%v, Mycelium=%v, Dream=%v)",
		nw.SoilDB.OK, nw.MyceliumDB.OK, nw.DreamDB.OK)
	return nw
}

func (nw *NexusWeave) initSchemas() {
	_, _ = nw.SoilDB.Run(`:create nexus_point { point_id: Int => label: String, x: Float, y: Float, z: Float, w: Float, stream_mask: Int, solidarity: Float, vec: <F32; 4> }`, nil)
	_, _ = nw.SoilDB.Run(`::hnsw create nexus_point:vec_idx { dim: 4, m: 16, dtype: F32, fields: [vec], distance: Cosine, ef_construction: 64 }`, nil)
	_, _ = nw.MyceliumDB.Run(`:create nexus_edge { from_id: Int, to_id: Int => c0: Float, c1: Float, c2: Float, c3: Float, c4: Float, wav_scale: Float, solidarity: Float }`, nil)
	_, _ = nw.DreamDB.Run(`:create dream_trace { ts: Int, point_id: Int => stream_mask: Int, energy: Float, dopamine: Float }`, nil)
}

func (nw *NexusWeave) seedInitialMeadow() {
	nw.mu.Lock()
	defer nw.mu.Unlock()

	for gx := 0; gx < 200; gx++ {
		for gy := 0; gy < 200; gy++ {
			id := uint64(gx*200 + gy + 1)
			nw.Points[id] = &NexusPoint{
				ID: id, X: float32(gx) / 200.0, Y: float32(gy) / 200.0, Z: 0.1, W: 0.1,
				Threshold: 1.15, Solidarity: 0.85,
				Liquid: CfCCell{TauBase: 300, WIn: 0.9, WRec: 0.4},
			}
		}
	}

	hubs := []struct {
		id         uint64
		label      string
		x, y, z, w float32
		mask       uint32
		dept       string
	}{
		{100001, "Перекрёсток: ERP Склад × Цех OpenSCAD", 0.25, 0.30, 0.50, 0.80, StreamERP | StreamWorkshop, "dept_05_smollm"},
		{100002, "Перекрёсток: ERP Финансы × Аналитика 4D", 0.75, 0.30, 0.60, 0.85, StreamERP | StreamVoice4D, "dept_04_gemma"},
		{100003, "Перекрёсток: Пульс ОЗУ × Солидарность Роя", 0.50, 0.80, 0.90, 0.95, StreamSystem | StreamDepts, "dept_01_fast"},
		{100004, "Перекрёсток: Голос 4D × Схемотехник ERP", 0.50, 0.20, 0.40, 0.70, StreamVoice4D | StreamERP, "dept_02_extract"},
	}

	for i, h := range hubs {
		pt := &NexusPoint{
			ID: h.id, Label: h.label, X: h.x, Y: h.y, Z: h.z, W: h.w,
			StreamMask: h.mask, Threshold: 0.85, Solidarity: 0.95,
			Liquid: CfCCell{TauBase: 200, WIn: 1.1, WRec: 0.5},
			Pollen: EncodePollen(h.label, h.dept),
			Flower: NewDefaultFlower(h.label, h.dept),
		}
		nw.Points[h.id] = pt

		for k := 0; k < 16; k++ {
			targetID := uint64((i*37+k*13)%40000 + 1)
			nw.Edges[h.id] = append(nw.Edges[h.id], &KanWavEdge{
				FromID: h.id, ToID: targetID,
				Coeffs: [5]float32{0.2, 0.55, 0.15, -0.05, 0.02},
				WavScale: 0.8, Solidarity: 0.92,
			})
		}
	}
}

func (nw *NexusWeave) IntersectStreams(label string, x, y, z, w float32, mask uint32, energy float32) *NexusPoint {
	now := time.Now().UnixMilli()
	gx := int(math.Abs(float64(x))*199) % 200
	gy := int(math.Abs(float64(y))*199) % 200
	id := uint64(gx*200 + gy + 1)

	nw.mu.Lock()
	nw.TotalWaves++
	pt := nw.Points[id]
	if pt == nil {
		pt = &NexusPoint{
			ID: id, X: x, Y: y, Z: z, W: w,
			Threshold: 1.0, Solidarity: 0.85,
			Liquid: CfCCell{TauBase: 250, WIn: 1.0, WRec: 0.4},
		}
		nw.Points[id] = pt
	}
	if label != "" {
		pt.Label = label
	}
	pt.StreamMask |= mask
	pt.Hits++
	dt := float32(now - pt.LastHitMs)
	pt.LastHitMs = now

	liq := pt.Liquid.Step(energy, dt)
	synergy := float32(1.0 + 0.25*float64(bitsCount(pt.StreamMask)-1))
	pt.Potential += float32(math.Abs(float64(liq))) * synergy * pt.Solidarity

	fired := pt.Potential >= pt.Threshold
	if fired {
		pt.Potential = 0
		pt.Fires++
		nw.TotalFires++
	}
	nw.mu.Unlock()

	if fired {
		nw.propagate(pt, energy*synergy, now)
	}
	return pt
}

func (nw *NexusWeave) propagate(src *NexusPoint, signal float32, now int64) {
	nw.mu.RLock()
	edges := nw.Edges[src.ID]
	flower := src.Flower
	dop := nw.Dopamine
	nw.mu.RUnlock()

	var ripple [16]float32
	for i, e := range edges {
		out := e.Eval(signal, now-e.LastSpikeMs)
		e.LastSpikeMs = now
		e.UpdateSTDP(signal, dop, 0.01)
		if i < 16 {
			ripple[i] = out
		}
	}

	if flower != nil {
		dec := flower.Forward(ripple)
		nw.mu.Lock()
		msg := fmt.Sprintf("[%s] Точка #%d (%s) -> резонанс %.2f (уверенность %.2f) -> %s",
			time.Now().Format("15:04:05"), src.ID, src.Label, dec[0], dec[1], flower.TargetDept)
		nw.RecentLog = append(nw.RecentLog, msg)
		if len(nw.RecentLog) > 40 {
			nw.RecentLog = nw.RecentLog[len(nw.RecentLog)-40:]
		}
		nw.mu.Unlock()

		if nw.OnDecision != nil && dec[1] > 0.35 {
			nw.OnDecision(src, dec[0])
		}
	}
}

func (nw *NexusWeave) RunDreamConsolidation() int {
	nw.mu.Lock()
	nw.DreamCycles++
	var active []*NexusPoint
	for _, pt := range nw.Points {
		if pt.StreamMask != 0 || pt.Hits > 0 {
			active = append(active, pt)
		}
	}
	dop := nw.Dopamine
	nw.mu.Unlock()

	saved := 0
	for _, pt := range active {
		q := fmt.Sprintf("?[point_id, label, x, y, z, w, stream_mask, solidarity, vec] <- [[%d, %q, %f, %f, %f, %f, %d, %f, vec([%f, %f, %f, %f])]] :put nexus_point { point_id => label, x, y, z, w, stream_mask, solidarity, vec }",
			pt.ID, pt.Label, pt.X, pt.Y, pt.Z, pt.W, pt.StreamMask, pt.Solidarity, pt.X, pt.Y, pt.Z, pt.W)
		if _, err := nw.SoilDB.Run(q, nil); err == nil {
			saved++
		}
		dq := fmt.Sprintf("?[ts, point_id, stream_mask, energy, dopamine] <- [[%d, %d, %d, %f, %f]] :put dream_trace { ts, point_id => stream_mask, energy, dopamine }",
			time.Now().UnixMilli(), pt.ID, pt.StreamMask, pt.Potential, dop)
		_, _ = nw.DreamDB.Run(dq, nil)
	}
	return saved
}

func bitsCount(m uint32) int {
	c := 0
	for m != 0 {
		c += int(m & 1)
		m >>= 1
	}
	return c
}
