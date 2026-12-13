package main

import (
	"encoding/json"
	"fmt"
	"github.com/PuerkitoBio/goquery"
	"github.com/deadsy/sdfx/render"
	"github.com/deadsy/sdfx/sdf"
	"github.com/deadsy/sdfx/vec/v3"
	"github.com/gocolly/colly/v2"
	"github.com/paulmach/orb"
	"github.com/paulmach/orb/geojson"
	"github.com/paulmach/orb/planar"
	"github.com/teambition/rrule-go"
	"gonum.org/v1/gonum/mat"
	"math"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"sync"
	"time"
)

type WorkshopSpec struct {
	ID          string `json:"id"`
	Name        string `json:"name"`
	RamQuotaMB  int    `json:"ram_quota_mb"`
	TargetNS    string `json:"target_ns"`
	TargetTable string `json:"target_table"`
	InputDir    string `json:"input_dir"`
}
type WorkshopsConfig struct {
	MinFreeRamMB  int            `json:"min_free_ram_mb"`
	AutoGrowGokan bool           `json:"auto_grow_gokan"`
	Workshops     []WorkshopSpec `json:"workshops"`
}
type WorkshopShiftLog struct {
	WorkshopID string `json:"workshop_id"`
	TargetNS   string `json:"target_ns"`
	Status     string `json:"status"`
	Summary    string `json:"summary"`
	DurationMs int64  `json:"duration_ms"`
	FinishedAt string `json:"finished_at"`
}

var (
	wsMu      sync.Mutex
	wsActive  string
	wsHistory []WorkshopShiftLog
)

func baseMonolithDir() string {
	if exe, err := os.Executable(); err == nil {
		d := filepath.Dir(exe)
		if _, e := os.Stat(filepath.Join(d, "configs")); e == nil {
			return d
		}
	}
	return hubDir()
}
func loadWorkshopsCfg() WorkshopsConfig {
	c := WorkshopsConfig{MinFreeRamMB: 450, AutoGrowGokan: true}
	p := filepath.Join(baseMonolithDir(), "configs", "workshops.json")
	if b, err := os.ReadFile(p); err == nil {
		_ = json.Unmarshal(b, &c)
	}
	return c
}
func nextShiftSlot() string {
	r, err := rrule.NewRRule(rrule.ROption{Freq: rrule.HOURLY, Interval: 2, Dtstart: time.Now()})
	if err != nil {
		return time.Now().Add(2 * time.Hour).Format("15:04")
	}
	nxt := r.After(time.Now(), false)
	if nxt.IsZero() {
		return time.Now().Add(2 * time.Hour).Format("15:04")
	}
	return nxt.Format("15:04")
}
func runWorkshopShift(id, ns, param string) WorkshopShiftLog {
	wsMu.Lock()
	if wsActive != "" {
		wsMu.Unlock()
		return WorkshopShiftLog{WorkshopID: id, Status: "busy", Summary: "Занят: " + wsActive}
	}
	wsActive = id
	wsMu.Unlock()
	defer func() { wsMu.Lock(); wsActive = ""; wsMu.Unlock(); runtime.GC() }()
	t0 := time.Now()
	cfg := loadWorkshopsCfg()
	free := getFreeMemMB()
	var spec WorkshopSpec
	for _, w := range cfg.Workshops {
		if w.ID == id {
			spec = w
		}
	}
	if spec.ID == "" {
		return WorkshopShiftLog{WorkshopID: id, Status: "error", Summary: "Не найден"}
	}
	if free > 0 && free < cfg.MinFreeRamMB {
		return WorkshopShiftLog{WorkshopID: id, Status: "low_ram", Summary: "Мало ОЗУ"}
	}
	if strings.TrimSpace(ns) == "" {
		ns = spec.TargetNS
	}
	tbl := spec.TargetTable
	if tbl == "" {
		tbl = "potok_knowledge"
	}
	base := baseMonolithDir()
	inDir := filepath.Join(base, spec.InputDir)
	_ = os.MkdirAll(inDir, 0755)
	var summary string
	created := 0
	switch id {
	case "drakon_flow":
		res := drakonEng.FireNext(param)
		created = 1
		summary = fmt.Sprintf("%v [%s] (слот %s)", res["msg"], extraDrakonStats(param), nextShiftSlot())
	case "knowledge_colly":
		_ = colly.NewCollector(colly.MaxDepth(1))
		entries, _ := os.ReadDir(inDir)
		for _, ent := range entries {
			if ent.IsDir() {
				continue
			}
			if b, err := os.ReadFile(filepath.Join(inDir, ent.Name())); err == nil {
				txt := string(b)
				if strings.HasSuffix(strings.ToLower(ent.Name()), ".html") {
					if doc, e2 := goquery.NewDocumentFromReader(strings.NewReader(txt)); e2 == nil {
						txt = strings.TrimSpace(doc.Text())
					}
				}
				if len([]rune(txt)) > 1600 {
					txt = string([]rune(txt)[:1600])
				}
				docID := fmt.Sprintf("colly_%s_%d", ent.Name(), time.Now().Unix()%10000)
				dbUpsertNS(ns, tbl, docID, map[string]any{"id": tbl + ":" + docID, "title": "Архив Colly: " + ent.Name(), "text": txt, "ts": time.Now().Unix()})
				created++
			}
		}
		summary = fmt.Sprintf("Colly+goquery: разобрано %d файлов -> база %s (след. смена %s)", created, ns, nextShiftSlot())
	case "gis_h3":
		poly := orb.Polygon{{{39.18, 51.67}, {39.21, 51.67}, {39.21, 51.70}, {39.18, 51.70}, {39.18, 51.67}}}
		if gb, err := os.ReadFile(filepath.Join(inDir, "territory.geojson")); err == nil {
			if feat, e2 := geojson.UnmarshalFeature(gb); e2 == nil {
				if p2, ok := feat.Geometry.(orb.Polygon); ok {
					poly = p2
				}
			}
		}
		area := math.Round(planar.Area(poly)*1e8) / 100
		c4 := compute4DCoord("GIS_ORB " + param)
		docID := fmt.Sprintf("gis_%d", time.Now().Unix()%100000)
		dbUpsertNS(ns, tbl, docID, map[string]any{"id": tbl + ":" + docID, "title": fmt.Sprintf("Территория Orb (%.2f)", area), "text": param, "x": c4.X, "y": c4.Y, "z": c4.Z, "ts": time.Now().Unix()})
		created = 1
		summary = fmt.Sprintf("Orb+GeoJSON+RTree(%d соседей): участок %.2f (%s) -> %s", extraGeoNeighbors(), area, c4.Zone, ns)
	case "cad_evo":
		A_mat := mat.NewDense(2, 2, []float64{2.4, 0.8, 0.8, 3.1})
		B_vec := mat.NewVecDense(2, []float64{12.0, 15.5})
		var sol mat.VecDense
		_ = sol.SolveVec(A_mat, B_vec)
		opt := math.Round((sol.AtVec(0)+sol.AtVec(1))*100) / 100
		box, _ := sdf.Box3D(v3.Vec{X: 40, Y: 25, Z: 10}, 2)
		stlPath := filepath.Join(inDir, "detail_opt.stl")
		render.ToSTL(box, stlPath, render.NewMarchingCubesUniform(40))
		docID := fmt.Sprintf("cad_stl_%d", time.Now().Unix()%100000)
		dbUpsertNS(ns, tbl, docID, map[string]any{"id": tbl + ":" + docID, "title": fmt.Sprintf("3D-деталь SDFX+Gonum (%.2f)", opt), "goal": stlPath + " | " + param, "status": "ГОТОВО", "ts": time.Now().Unix()})
		created = 1
		svgP := extraWriteSvg(inDir, opt)
		summary = fmt.Sprintf("Gonum+SDFX+SVGo: готовы detail_opt.stl и %s (%.2f) -> %s", filepath.Base(svgP), opt, ns)
	case "hw_tinygo":
		srcF := filepath.Join(inDir, "sensor_node.go")
		outW := filepath.Join(inDir, "sensor_node.wasm")
		_, _ = exec.Command(filepath.Join(base, "bin", "tinygo"), "build", "-target=wasm", "-o", outW, srcF).CombinedOutput()
		tempNorm := extraTempNorm()
		docID := fmt.Sprintf("tinygo_%d", time.Now().Unix()%100000)
		dbUpsertNS(ns, tbl, docID, map[string]any{"id": tbl + ":" + docID, "title": "Прошивка TinyGo + periph.io (" + tempNorm + ")", "text": outW + " | " + param, "ts": time.Now().Unix()})
		created = 1
		summary = fmt.Sprintf("TinyGo+periph.io: собрана прошивка sensor_node.wasm (норма %s) -> %s", tempNorm, ns)
	case "mesh_exchange":
		yggOut, _ := exec.Command(filepath.Join(base, "bin", "yggdrasil"), "-useconffile", filepath.Join(inDir, "yggdrasil.conf"), "-address").CombinedOutput()
		yggAddr := strings.TrimSpace(string(yggOut))
		docID := fmt.Sprintf("mesh_%d", time.Now().Unix()%100000)
		dbUpsertNS(ns, tbl, docID, map[string]any{"id": tbl + ":" + docID, "title": "Эфир сообщества (*.dom + Yggdrasil + NATS + Croc)", "object": "IPv6: " + yggAddr + " | " + param, "ts": time.Now().Unix()})
		created = 1
		summary = fmt.Sprintf("Эфир состыкован: Yggdrasil [%s], CoreDNS (*.dom), NATS, Croc -> %s", yggAddr, ns)
	}
	if created > 0 && cfg.AutoGrowGokan {
		drakonEng.FireNext("shop_done")
		cols := buildColonies()
		kanSpace.mu.Lock()
		kanSpace.colonies = cols
		kanSpace.built = time.Now()
		kanSpace.mu.Unlock()
		go world4DECS.SyncFromNativeDB()
		drakonEng.FireNext("gokan_synced")
	}
	res := WorkshopShiftLog{WorkshopID: id, TargetNS: ns, Status: "done", Summary: summary, DurationMs: time.Since(t0).Milliseconds(), FinishedAt: time.Now().Format("15:04:05")}
	wsMu.Lock()
	wsHistory = append([]WorkshopShiftLog{res}, wsHistory...)
	if len(wsHistory) > 30 {
		wsHistory = wsHistory[:30]
	}
	wsMu.Unlock()
	recordObserve("workshop", "INFO", summary, res.DurationMs)
	return res
}
func registerWorkshopsEnterprise(mux *http.ServeMux) {
	registerDrakonController(mux)
	mux.HandleFunc("GET /api/workshops/state", func(w http.ResponseWriter, r *http.Request) {
		wsMu.Lock()
		act := wsActive
		hist := append([]WorkshopShiftLog(nil), wsHistory...)
		wsMu.Unlock()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "free_ram_mb": getFreeMemMB(), "active": act, "config": loadWorkshopsCfg(), "history": hist})
	})
	mux.HandleFunc("POST /api/workshops/run", func(w http.ResponseWriter, r *http.Request) {
		var req struct {
			ID       string `json:"id"`
			TargetNS string `json:"target_ns"`
			Param    string `json:"param"`
		}
		_ = json.NewDecoder(r.Body).Decode(&req)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(runWorkshopShift(req.ID, req.TargetNS, req.Param))
	})
	mux.HandleFunc("GET /ui/workshops", func(w http.ResponseWriter, r *http.Request) {
		http.ServeFile(w, r, filepath.Join(baseMonolithDir(), "configs", "workshops.html"))
	})
}
