package main

import (
	"encoding/json"
	"fmt"
	"math"
	"net/http"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"
)

func colAt(s []string, i int) string { if i >= 0 && i < len(s) { return s[i] }; return "" }

func isNodeUra4D(nodeID string) bool {
	if !cozo4D.ready || strings.TrimSpace(nodeID) == "" {
		return true
	}
	cozo4D.mu.Lock()
	defer cozo4D.mu.Unlock()
	res, err := cozo4D.runQ("?[slot, prop_ok] := *node_slot{node_id: $nid, slot, prop_ok @ 'NOW'}", map[string]any{"nid": nodeID})
	if err != nil || len(res.Rows) == 0 {
		return true
	}
	for _, r := range res.Rows {
		if len(r) > 1 {
			if ok, isBool := r[1].(bool); isBool && !ok {
				return false
			}
		}
	}
	return true
}

func initInfiniteDrakonCozo() {
	if !cozo4D.ready {
		return
	}
	cozo4D.mu.Lock()
	prev := cozo4D.LastErr
	_, _ = cozo4D.runQ(":create infinite_schema { id: String => parent_id: String, lod: Int, kind: String, title: String, explain: String, state: String, ura: Bool, x: Float, y: Float, z: Float, w: Float, scale_m: Float }", nil)
	cozo4D.LastErr = prev
	cozo4D.mu.Unlock()
	seedInfiniteFieldFromAllBases()
}

func seedInfiniteFieldFromAllBases() int {
	if !cozo4D.ready {
		return 0
	}
	var rows [][]any

	// LOD 0: Макро-уровень (Километровое пространство систем)
	rows = append(rows,
		[]any{"sys_varanasi", "", 0, "organism", "Единый Организм Варанаси (Ядро ИИ + Память)", "Объединяет две базы знаний, 312D-Толмачей, 40K GoKAN и шину NATS", "УРА: В СТРОЮ", true, 0.0, 0.0, 0.0, 0.0, 1000.0},
		[]any{"sys_polyana", "", 0, "factory", "Производственный Контур Поляна-М1", "Полный цикл сборки техники: от чертежей ДРАКОН и 3D-САПР до датчиков", "АКТИВЕН", true, 420.0, 60.0, -280.0, 0.4, 800.0},
	)

	// LOD 1: Агрегаты и функциональные узлы (10-100 м)
	rows = append(rows,
		[]any{"agg_chassis", "sys_polyana", 1, "assembly", "Ходовая часть и несущая рама", "Швеллерная рама 09Г2С, передний качающийся мост и ведущие колёса", "СОБРАНО", true, 360.0, 40.0, -240.0, 0.35, 80.0},
		[]any{"agg_powertrain", "sys_polyana", 1, "assembly", "Силовая установка и трансмиссия КПП", "Двигатель 15 л.с., ременное сцепление, КПП 4+1 и понижающая передача", "КОНТРОЛЬ ДОПУСКОВ", true, 460.0, 80.0, -310.0, 0.45, 80.0},
		[]any{"agg_hydraulics", "sys_polyana", 1, "assembly", "Гидросистема и 3-точечная навеска", "Насос НШ-10, распределитель Р80 с плавающим режимом и плуг/фреза", "СОБРАНО", true, 490.0, 20.0, -220.0, 0.40, 80.0},
		[]any{"agg_neural", "sys_varanasi", 1, "neural", "Нейро-символический мозг (312D + 40K GoKAN)", "Семантическая проекция смыслов в 4D-поле и графовый контроль CozoDB", "УРА: СИНХРОННО", true, -40.0, 35.0, 45.0, -0.3, 120.0},
	)

	// LOD 2: Детали из BOM трактора (1-10 м)
	bomRaw, err := os.ReadFile(filepath.Join(baseMonolithDir(), "workshops", "tractor_bom", "bom_parts.csv"))
	if err == nil {
		for idx, ln := range strings.Split(string(bomRaw), "\n") {
			cols := strings.Split(strings.TrimSpace(ln), ";")
			if len(cols) < 9 || colAt(cols, 0) == "id" {
				continue
			}
			id := colAt(cols, 0)
			title := colAt(cols, 3)
			mat := colAt(cols, 4)
			spec := colAt(cols, 5)
			how := colAt(cols, 7)
			why := colAt(cols, 8)
			parent := "agg_powertrain"
			if id == "tr_02_frame" || id == "tr_03_front_axle" || id == "tr_08_wheels" {
				parent = "agg_chassis"
			} else if id == "tr_09_hydraulics" || id == "tr_10_hitch_plow" {
				parent = "agg_hydraulics"
			}
			ura := isNodeUra4D(id)
			stTxt := "УРА — Готово к стыковке"
			if !ura {
				stTxt = "ПЛАВЛЕНИЕ — Требуется контроль"
			}
			ang := float64(idx) * 0.65
			x := 430.0 + math.Cos(ang)*32.0
			y := 65.0 + float64(idx-5)*4.5
			z := -285.0 + math.Sin(ang)*32.0
			explain := fmt.Sprintf("Материал: %s (%s). Сборка: %s. Смысл: %s", mat, spec, how, why)
			rows = append(rows, []any{id, parent, 2, "part_drakon", title, explain, stTxt, ura, x, y, z, 0.5, 6.0})
		}
	}

	// LOD 3: Микро-уровень датчиков и 3D-чертежей
	rows = append(rows,
		[]any{"sens_gear_temp", "tr_07_gear_low", 3, "sensor_nats", "Датчик температуры КПП (NATS sensors.temp)", "Контролирует нагрев шестерни 20ХН3А: до 80°C — норма (УРА), выше 80°C — отвод", "ОНЛАЙН (:4222)", isNodeUra4D("tr_07_gear_low"), 438.0, 68.0, -281.0, 0.55, 0.5},
		[]any{"cad_gear_stl", "tr_07_gear_low", 3, "cad_sdfx", "3D-модель шестерни (tr_07_gear_low.stl)", "Параметрическая сетка Z1=14, Z2=42, m=2.5 (Ø105x60 мм) из цеха SDFX/OpenSCAD", "ВЫТОЧЕНО (872 КБ)", true, 436.0, 66.0, -283.0, 0.55, 0.5},
	)

	// Живые карточки из обеих основных баз в бесконечное пространство
	for _, ns := range []string{"amber/society", "polyana_2/base"} {
		for _, tbl := range []string{"boot_pack", "wisdom_library", "plan_directive", "cad_products", "drakon_schemes"} {
			for idx, rec := range dbGetTable(ns, tbl) {
				id := strField(rec, "id")
				if id == "" {
					id = fmt.Sprintf("%s_%d", tbl, idx)
				}
				fullID := "obj:" + ns + ":" + tbl + ":" + id
				ttl := strField(rec, "title", "name")
				if ttl == "" {
					ttl = id
				}
				txt := cardText(rec)
				if len([]rune(txt)) > 240 {
					txt = string([]rune(txt)[:240]) + "..."
				}
				c4 := compute4DCoord(ttl + " " + txt)
				parent := "agg_neural"
				if ns == "polyana_2/base" {
					parent = "sys_polyana"
				}
				rows = append(rows, []any{fullID, parent, 2, tbl, ttl, txt, "В БАЗЕ ЗНАНИЙ", true, c4.X * 0.35, c4.Y * 0.35, c4.Z * 0.35, -0.2, 12.0})
			}
		}
	}

	cozo4D.mu.Lock()
	_, _ = cozo4D.runQ("?[id, parent_id, lod, kind, title, explain, state, ura, x, y, z, w, scale_m] \x3c- $rows\n:put infinite_schema { id => parent_id, lod, kind, title, explain, state, ura, x, y, z, w, scale_m }", map[string]any{"rows": rows})
	cozo4D.mu.Unlock()
	return len(rows)
}

func queryInfiniteField(cx, cy, cz, radius float64, maxLOD int, q string) ([]map[string]any, int) {
	if !cozo4D.ready {
		return nil, 0
	}
	cozo4D.mu.Lock()
	res, err := cozo4D.runQ("?[id, parent_id, lod, kind, title, explain, state, ura, x, y, z, w, scale_m] := *infinite_schema{id, parent_id, lod, kind, title, explain, state, ura, x, y, z, w, scale_m}, lod \x3c= $max_lod", map[string]any{"max_lod": maxLOD})
	cozo4D.mu.Unlock()
	if err != nil {
		return nil, 0
	}
	ql := strings.ToLower(strings.TrimSpace(q))
	childMap := map[string][]string{}
	for _, r := range res.Rows {
		pid := rowStr(r, 1)
		if pid != "" {
			childMap[pid] = append(childMap[pid], rowStr(r, 0))
		}
	}
	var out []map[string]any
	for _, r := range res.Rows {
		id := rowStr(r, 0)
		ttl := rowStr(r, 4)
		exp := rowStr(r, 5)
		x, y, z := rowF64(r, 8), rowF64(r, 9), rowF64(r, 10)
		dist := math.Sqrt((x-cx)*(x-cx) + (y-cy)*(y-cy) + (z-cz)*(z-cz))
		if radius > 0 && dist > radius && ql == "" {
			continue
		}
		if ql != "" && !strings.Contains(strings.ToLower(ttl+" "+exp+" "+id), ql) {
			continue
		}
		ura := false
		if len(r) > 7 {
			ura = rowStr(r, 7) == "true"
		}
		out = append(out, map[string]any{
			"id": id, "parent_id": rowStr(r, 1), "lod": int(rowF64(r, 2)), "kind": rowStr(r, 3),
			"title": ttl, "explain": exp, "state": rowStr(r, 6), "ura": ura,
			"x": math.Round(x*100) / 100, "y": math.Round(y*100) / 100, "z": math.Round(z*100) / 100,
			"w": rowF64(r, 11), "scale_meters": rowF64(r, 12), "children": childMap[id],
		})
	}
	total := len(out)
	if len(out) > 250 {
		out = out[:250]
	}
	return out, total
}

func registerInfiniteDrakonField(mux *http.ServeMux) {
	go func() {
		time.Sleep(3200 * time.Millisecond)
		initInfiniteDrakonCozo()
	}()
	mux.HandleFunc("GET /api/drakon/field", func(w http.ResponseWriter, r *http.Request) {
		q := r.URL.Query()
		cx, _ := strconv.ParseFloat(q.Get("cx"), 64)
		cy, _ := strconv.ParseFloat(q.Get("cy"), 64)
		cz, _ := strconv.ParseFloat(q.Get("cz"), 64)
		rad := 2000.0
		if v, err := strconv.ParseFloat(q.Get("radius"), 64); err == nil && v > 0 {
			rad = v
		}
		maxLOD := 3
		if v, err := strconv.Atoi(q.Get("lod")); err == nil && v >= 0 {
			maxLOD = v
		}
		nodes, total := queryInfiniteField(cx, cy, cz, rad, maxLOD, q.Get("q"))
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{
			"ok": true, "space": "INFINITE_DRAKON_4D",
			"camera": map[string]any{"cx": cx, "cy": cy, "cz": cz, "radius": rad, "max_lod": maxLOD},
			"visible_count": len(nodes), "matched_total": total, "nodes": nodes,
		})
	})
	mux.HandleFunc("POST /api/drakon/field/sync", func(w http.ResponseWriter, r *http.Request) {
		n := seedInfiniteFieldFromAllBases()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "indexed_schemas": n})
	})

	mux.HandleFunc("POST /api/drakon/field/upsert", func(w http.ResponseWriter, r *http.Request) {
		var in map[string]any
		_ = json.NewDecoder(r.Body).Decode(&in)
		if in == nil {
			in = map[string]any{}
		}
		id := strField(in, "id")
		if id == "" {
			id = fmt.Sprintf("node_%d", time.Now().UnixNano()%1000000)
		}
		ttl := strField(in, "title")
		if ttl == "" {
			ttl = id
		}
		exp := strField(in, "explain")
		pid := strField(in, "parent_id")
		kind := strField(in, "kind")
		if kind == "" {
			kind = "schema_4d"
		}
		st := strField(in, "state")
		if st == "" {
			st = "АКТИВНО"
		}
		ura := true
		if v, ok := in["ura"].(bool); ok {
			ura = v
		}
		lod := int(rowF64([]any{in["lod"]}, 0))
		x, y, z, wVal := rowF64([]any{in["x"]}, 0), rowF64([]any{in["y"]}, 0), rowF64([]any{in["z"]}, 0), rowF64([]any{in["w"]}, 0)
		scM := 20.0
		if v, ok := in["scale_meters"].(float64); ok && v > 0 {
			scM = v
		}
		cozo4D.mu.Lock()
		_, err := cozo4D.runQ("?[id, parent_id, lod, kind, title, explain, state, ura, x, y, z, w, scale_m] \x3c- $rows\n:put infinite_schema { id => parent_id, lod, kind, title, explain, state, ura, x, y, z, w, scale_m }", map[string]any{
			"rows": [][]any{{id, pid, lod, kind, ttl, exp, st, ura, x, y, z, wVal, scM}},
		})
		cozo4D.mu.Unlock()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": err == nil, "id": id})
	})
}
