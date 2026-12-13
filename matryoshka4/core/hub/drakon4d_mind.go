package main

import (
	"encoding/json"
	"fmt"
	"github.com/bits-and-blooms/bitset"
	"net/http"
	"strings"
	"time"
)

type Drakon4DNode struct {
	ID     string  `json:"id"`
	Title  string  `json:"title"`
	Axis   string  `json:"axis"`
	Organ  string  `json:"organ"`
	X      float64 `json:"x"`
	Y      float64 `json:"y"`
	Z      float64 `json:"z"`
	W      float64 `json:"w"`
	Active bool    `json:"active"`
}

func runDrakon4DMonolith(goal string, execShop bool) map[string]any {
	t0 := time.Now()
	g := strings.TrimSpace(goal)
	if g == "" {
		g = "Единое развитие Узла Варанаси"
	}
	hits312 := tolmachSearchObraz(g, 3)
	c4 := compute4DCoord(g)
	bs := bitset.New(8).Set(0).Set(1).Set(2).Set(3).Set(4).Set(5)
	cases := drakonEng.QueryCase(g)
	b1 := len(dbGetTable("amber/society", "potok_knowledge")) + len(dbGetTable("amber/society", "wisdom_library"))
	b2 := len(dbGetTable("polyana_2/base", "boot_pack")) + len(dbGetTable("polyana_2/base", "potok_knowledge")) + len(dbGetTable("polyana_2/base", "wisdom_library"))
	shopID := "cad_evo"
	gl := strings.ToLower(g)
	if strings.Contains(gl, "датчик") || strings.Contains(gl, "прошив") || strings.Contains(gl, "tinygo") {
		shopID = "hw_tinygo"
	}
	if strings.Contains(gl, "карт") || strings.Contains(gl, "территор") || strings.Contains(gl, "поляна") {
		shopID = "gis_h3"
	}
	if strings.Contains(gl, "архив") || strings.Contains(gl, "текст") || strings.Contains(gl, "знан") {
		shopID = "knowledge_colly"
	}
	if strings.Contains(gl, "сеть") || strings.Contains(gl, "эфир") || strings.Contains(gl, "обмен") {
		shopID = "mesh_exchange"
	}
	free := getFreeMemMB()
	ramOK := free == 0 || free >= 450
	var shopRes any
	if execShop && ramOK {
		shopRes = runWorkshopShift(shopID, "polyana_2/base", g)
	}
	nodes := []Drakon4DNode{
		{ID: "d1", Title: "1. Вход цели в ДРАКОН-4D: " + g, Axis: "shampur", Organ: "gateway", X: 0, Y: 0.45, Z: 0, W: 1.0, Active: true},
		{ID: "d2", Title: fmt.Sprintf("2. 312D-Толмачи (образов=%d) + 40K GoKAN (%s)", len(hits312), c4.Zone), Axis: "shampur", Organ: "tolmach_gokan", X: 0, Y: 0.25, Z: c4.Z * 0.2, W: 1.0, Active: true},
		{ID: "d3", Title: fmt.Sprintf("3. Мост двух баз: amber/society (%d) <-> polyana_2/base (%d)", b1, b2), Axis: "shampur", Organ: "dual_nativedb", X: 0, Y: 0.05, Z: 0.1, W: 1.0, Active: true},
		{ID: "d4", Title: fmt.Sprintf("4. Память chromem-go (%d) + bitset (%d/6 органов в строю)", len(cases), bs.Count()), Axis: "shampur", Organ: "chromem_bitset", X: 0, Y: -0.15, Z: 0, W: 1.0, Active: true},
		{ID: "d5_yes", Title: fmt.Sprintf("5 [Да • Шампур]: Цех %s (ОЗУ %d МБ)", shopID, free), Axis: "shampur", Organ: shopID, X: 0, Y: -0.35, Z: 0, W: 1.0, Active: ramOK},
		{ID: "d5_no", Title: "5 [Нет • Отвод вправо]: Санитар ОЗУ + обход LFM2.5", Axis: "risk_right", Organ: "sanitar_llm", X: 0.32, Y: -0.35, Z: 0.15, W: 0.5, Active: !ramOK},
		{ID: "d6", Title: "6. Итог: Единый монолит обновлён, эфир Yggdrasil/NATS активен", Axis: "shampur", Organ: "monolith_whole", X: 0, Y: -0.52, Z: 0, W: 1.0, Active: true},
	}
	dbUpsertNS("amber/society", "thought_node", fmt.Sprintf("d4d_%d", time.Now().Unix()%100000), map[string]any{"title": "ДРАКОН-4D: " + g, "text": fmt.Sprintf("Цех %s | Базы %d+%d | GoKAN %s", shopID, b1, b2, c4.Zone), "x": c4.X, "y": c4.Y, "z": c4.Z, "ts": time.Now().Unix()})
	return map[string]any{"ok": true, "monolith": "DRAKON-4D-WHOLE", "goal": g, "selected_shop": shopID, "base1_docs": b1, "base2_docs": b2, "gokan_zone": c4.Zone, "free_ram_mb": free, "mesh": meshBus.Status(), "shop_result": shopRes, "nodes": nodes, "duration_ms": time.Since(t0).Milliseconds()}
}
func registerDrakon4DMind(mux *http.ServeMux) {
	mux.HandleFunc("POST /api/drakon/mind4d", func(w http.ResponseWriter, r *http.Request) {
		var req struct {
			Goal        string `json:"goal"`
			ExecuteShop bool   `json:"execute_shop"`
		}
		_ = json.NewDecoder(r.Body).Decode(&req)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(runDrakon4DMonolith(req.Goal, req.ExecuteShop))
	})
	mux.HandleFunc("GET /api/drakon/mind4d", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(runDrakon4DMonolith("Текущее состояние единого организма ДРАКОН-4D", false))
	})
}
