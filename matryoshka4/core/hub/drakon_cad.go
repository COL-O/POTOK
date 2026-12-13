package main

import (
	"encoding/json"
	"fmt"
	"github.com/deadsy/sdfx/render"
	"github.com/deadsy/sdfx/sdf"
	"github.com/deadsy/sdfx/vec/v3"
	"math"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"time"
)

type CadNode struct {
	ID     string  `json:"id"`
	Kind   string  `json:"kind"`
	Label  string  `json:"label"`
	Radius float64 `json:"radius"`
	Height float64 `json:"height"`
	Active bool    `json:"active"`
}

func buildBomNodes(nodeID string) (string, string, []CadNode) {
	b := baseMonolithDir()
	raw, err := os.ReadFile(filepath.Join(b, "workshops", "tractor_bom", "bom_parts.csv"))
	title := nodeID
	spec := ""
	mat := ""
	if err == nil {
		for _, ln := range strings.Split(string(raw), "\n") {
			cols := strings.Split(strings.TrimSpace(ln), ";")
			if len(cols) >= 6 && cols[0] == nodeID {
				title = cols[3]
				mat = cols[4]
				spec = cols[5]
				break
			}
		}
	}
	switch nodeID {
	case "tr_07_gear_low":
		// Z1=14 (D=35 -> R=17.5), Z2=42 (D=105 -> R=52.5), m=2.5, вал Ø25
		return title + " [" + spec + "]", mat + " | " + spec, []CadNode{
			{ID: "hub_l", Kind: "start", Label: "Ступица левая Ø25", Radius: 16.0, Height: 10.0, Active: true},
			{ID: "z2_42", Kind: "process", Label: "Венец Z2=42 (m=2.5, D=105мм)", Radius: 52.5, Height: 18.0, Active: true},
			{ID: "neck", Kind: "process", Label: "Шейка вилки переключения", Radius: 22.0, Height: 12.0, Active: true},
			{ID: "z1_14", Kind: "end", Label: "Шестерня Z1=14 (m=2.5, D=35мм)", Radius: 17.5, Height: 20.0, Active: true},
		}
	case "tr_05_clutch":
		// Шкивы Ø90 -> Ø220 (3 ручья профиля Б)
		return title + " [" + spec + "]", mat + " | " + spec, []CadNode{
			{ID: "p_drive", Kind: "start", Label: "Ведущий шкив Ø90 (3 ручья)", Radius: 45.0, Height: 48.0, Active: true},
			{ID: "belt_g", Kind: "question", Label: "Ручей ремня 3хБ-1400", Radius: 36.0, Height: 10.0, Active: true},
			{ID: "p_driven", Kind: "end", Label: "Ведомый шкив Ø220 (i=2.44)", Radius: 110.0, Height: 52.0, Active: true},
		}
	case "tr_04_engine":
		// Двигатель 15 л.с., вал Ø25 мм
		return title + " [" + spec + "]", mat + " | " + spec, []CadNode{
			{ID: "crank", Kind: "start", Label: "Картер 420 см3", Radius: 95.0, Height: 85.0, Active: true},
			{ID: "cyl", Kind: "process", Label: "Цилиндр с рёбрами охлаждения", Radius: 62.0, Height: 75.0, Active: true},
			{ID: "shaft", Kind: "end", Label: "Выходной вал Ø25 мм", Radius: 12.5, Height: 45.0, Active: true},
		}
	case "tr_08_wheels":
		return title + " [" + spec + "]", mat + " | " + spec, []CadNode{
			{ID: "rim", Kind: "start", Label: "Обод 12 дюймов (4x98)", Radius: 152.0, Height: 90.0, Active: true},
			{ID: "tire", Kind: "end", Label: "Шина 6.5-12 Ёлочка", Radius: 295.0, Height: 165.0, Active: true},
		}
	case "tr_09_hydraulics":
		return title + " [" + spec + "]", mat + " | " + spec, []CadNode{
			{ID: "cyl_body", Kind: "start", Label: "Гильза Ц40х200 (16 МПа)", Radius: 25.0, Height: 140.0, Active: true},
			{ID: "rod", Kind: "end", Label: "Шток хромированный Ø25", Radius: 12.5, Height: 110.0, Active: true},
		}
	default:
		if spec == "" {
			spec = "Габарит по чертежу ДРАКОН"
		}
		return title, mat + " | " + spec, []CadNode{
			{ID: "n1", Kind: "start", Label: "Опорный узел: " + title, Radius: 24, Height: 10, Active: true},
			{ID: "n2", Kind: "question", Label: "Силовой контур", Radius: 16, Height: 22, Active: true},
			{ID: "n3", Kind: "end", Label: "Стыковочный фланец", Radius: 21, Height: 9, Active: true},
		}
	}
}

func runDrakonCadPipeline(nodeID, title string, nodes []CadNode, openGui bool) map[string]any {
	specNote := ""
	if strings.TrimSpace(nodeID) != "" && len(nodes) == 0 {
		title, specNote, nodes = buildBomNodes(strings.TrimSpace(nodeID))
	}
	if strings.TrimSpace(title) == "" {
		title = "Узел_ДРАКОН_4D"
	}
	if len(nodes) == 0 {
		nodes = []CadNode{
			{ID: "n1", Kind: "start", Label: "Основание", Radius: 20, Height: 6, Active: true},
			{ID: "n2", Kind: "question", Label: "Ствол", Radius: 13, Height: 16, Active: true},
			{ID: "n3", Kind: "end", Label: "Венец GoKAN", Radius: 17, Height: 8, Active: true},
		}
	}
	base := baseMonolithDir()
	outDir := filepath.Join(base, "workshops", "drakon_flow")
	stem := "project_4d"
	if strings.TrimSpace(nodeID) != "" {
		outDir = filepath.Join(base, "workshops", "cad_evo")
		stem = strings.TrimSpace(nodeID)
	}
	_ = os.MkdirAll(outDir, 0755)

	var sb strings.Builder
	sb.WriteString("// ДРАКОН + OpenSCAD: " + title + "\n$fn = 64;\n")
	var parts []sdf.SDF3
	curZ := 0.0
	maxR := 0.0
	cnt := 0
	for _, n := range nodes {
		if !n.Active {
			continue
		}
		cnt++
		r := math.Max(2, n.Radius)
		h := math.Max(2, n.Height)
		if r > maxR {
			maxR = r
		}
		sb.WriteString(fmt.Sprintf("// %s\ntranslate([0,0,%.1f]) cylinder(h=%.1f,r=%.1f);\n", n.Label, curZ, h, r))
		if c, err := sdf.Cylinder3D(h, r, 0.8); err == nil {
			parts = append(parts, sdf.Transform3D(c, sdf.Translate3d(v3.Vec{X: 0, Y: 0, Z: curZ + h/2})))
		}
		curZ += h
	}
	scadP := filepath.Join(outDir, stem+".scad")
	_ = os.WriteFile(scadP, []byte(sb.String()), 0644)
	stlP := filepath.Join(outDir, stem+".stl")
	if len(parts) > 0 {
		render.ToSTL(sdf.Union3D(parts...), stlP, render.NewMarchingCubesUniform(56))
	}
	var stlBytes int64
	if fi, err := os.Stat(stlP); err == nil {
		stlBytes = fi.Size()
	}

	cadID := "cad_" + stem
	dbUpsertNS("polyana_2/base", "cad_products", cadID, map[string]any{
		"id": "cad_products:" + cadID, "node_id": nodeID, "title": "3D-чертёж: " + title,
		"spec": specNote, "stl_path": stlP, "scad_path": scadP, "stl_bytes": stlBytes, "ts": time.Now().Unix(),
	})
	dbUpsertNS("amber/society", "plan_directive", "drakon_cad_last", map[string]any{
		"id": "plan_directive:drakon_cad_last", "title": "ДРАКОН-САПР: " + title, "text": stlP, "ts": time.Now().Unix(),
	})
	go world4DECS.SyncFromNativeDB()
	if openGui {
		cmd := exec.Command(filepath.Join(base, "bin", "openscad.AppImage"), scadP)
		cmd.Env = append(os.Environ(), "DISPLAY=:0")
		_ = cmd.Start()
	}
	msg := fmt.Sprintf("Выточено (%d ступеней, Ø%.0f×%.0f мм, STL %.1f КБ): %s.stl", cnt, maxR*2, curZ, float64(stlBytes)/1024.0, stem)
	return map[string]any{
		"ok": true, "node_id": nodeID, "title": title, "spec": specNote,
		"scad_path": scadP, "stl_path": stlP, "stl_bytes": stlBytes, "summary": msg,
	}
}

func registerDrakonCadHybrid(mux *http.ServeMux) {
	mux.HandleFunc("POST /api/drakon_cad/build", func(w http.ResponseWriter, r *http.Request) {
		var req struct {
			NodeID  string    `json:"node_id"`
			Title   string    `json:"title"`
			Nodes   []CadNode `json:"nodes"`
			OpenGui bool      `json:"open_gui"`
		}
		_ = json.NewDecoder(r.Body).Decode(&req)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(runDrakonCadPipeline(req.NodeID, req.Title, req.Nodes, req.OpenGui))
	})
	mux.HandleFunc("GET /ui/drakon_cad", func(w http.ResponseWriter, r *http.Request) {
		http.Redirect(w, r, "/ui/world4d", http.StatusFound)
	})
}
