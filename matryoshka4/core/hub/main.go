package main

import (
	"matryoshka_v3_hub/neuro_carpet"
	"bytes"
	"encoding/json"
	"fmt"
	"log"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"ergo.services/application/observer"
	"ergo.services/ergo"
	"ergo.services/ergo/gen"
)

func main() {
	for _, d := range allDepts {
		deptStates[d.ID] = &DeptState{Spec: d}
	}
	writeReadinessReport()
	registerEDFTypes()

	cfg := loadErgoHubCfg()
	opts := gen.NodeOptions{
		ShutdownTimeout: time.Duration(cfg.ShutdownTimeoutSec) * time.Second,
		Applications: []gen.ApplicationBehavior{
			&MatryoshkaV3App{},
			observer.CreateApp(observer.Options{Host: "127.0.0.1", Port: cfg.ObserverPort}),
		},
		Network: gen.NetworkOptions{
			Mode:   gen.NetworkModeEnabled,
			Cookie: cfg.Cookie,
		},
	}

	node, err := ergo.StartNode(gen.Atom(cfg.NodeName), opts)
	if err != nil {
		log.Fatal(err)
	}

	sigCh := make(chan os.Signal, 1)
	signal.Notify(sigCh, syscall.SIGINT, syscall.SIGTERM)
	go func() {
		<-sigCh
		node.Stop()
	}()

	sup := &Supervisor{Workers: make(map[string]*Child)}
	mux := http.NewServeMux()
	attachArenaAndKAN(mux, sup)
	// Полноценные нативные органы Матрёшки v3 внутри Главного Оркестранта
	registerVoiceV56(mux)
	startDigitalSpace(mux)
	registerPresetsTable(mux)
	registerSpaceFlush(mux)
	registerMemoryThermo(mux)
	registerFreedomRoles(mux)
	registerPlanStaff(mux)
	registerGoObserve(mux)
	registerPlanningPage(mux)
	registerDBExplorer(mux)
	registerCanonicalBridge(mux)
	registerKANBridge(mux)
	registerKAN4DSpace(mux)
	registerWorld4DECS(mux)
	registerCozo4DShapes(mux)
	registerWorkshopsEnterprise(mux)
	registerDrakonCadHybrid(mux)
	registerMeshBus(mux)
	registerSensorTelemetry(mux)
	registerDrakon4DMind(mux)
	registerInfiniteDrakonField(mux)
	registerColObrazEngine(mux)
	registerModelCarousel(mux)
	registerVoiceOrgan4D(mux)
	registerNativeDB(mux)
	registerTolmachONNX(mux)
	registerNativeDBExtra(mux)
	registerGoPages(mux)
	registerGraphPage(mux)
	registerCPUResources(mux)
	registerSettingsPage(mux)
	registerOrganismProxy(mux)
	registerServiceProxy(mux)
	registerOperativeField(mux)
	registerHarmony(mux)
	registerKanColonies(mux)
	registerSymbiosis(mux)
	registerObserverRuProxy(mux)
	registerOrganismBus(mux)
	registerSharedBases(mux)
	registerColCanon(mux)
	registerKanField(mux)
	registerProjectCompare(mux)
	registerERPBridge(mux)
	registerERPPull(mux)
	startERPWatcher()
	registerTeamCollective(mux)
	startWarmupController(mux)

	// Статика окна (modules/drakon/assembly) + /proxy связей — окно не падает в чужие порты напрямую.
	registerHubPages(mux)

	mux.HandleFunc("GET /{$}", func(w http.ResponseWriter, r *http.Request) {
		http.ServeFile(w, r, hubPath("hub.html"))
	})
	// Прямые адреса страницы узла: /hub.html, /hub и /index.html (старые закладки ведут на светлый хаб).
	for _, p := range []string{"GET /hub.html", "GET /hub", "GET /index.html"} {
		mux.HandleFunc(p, func(w http.ResponseWriter, r *http.Request) {
			http.ServeFile(w, r, hubPath("hub.html"))
		})
	}
	mux.HandleFunc("GET /api/v3/status", func(w http.ResponseWriter, r *http.Request) {
		hubMu.RLock()
		list := make([]DeptState, 0, len(allDepts))
		for _, d := range allDepts {
			list = append(list, *deptStates[d.ID])
		}
		hubMu.RUnlock()
		info, _ := node.Info()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{
			"ok":           true,
			"node":         cfg.NodeName,
			"app_mode":     "Permanent",
			"uptime_sec":   info.Uptime,
			"processes":    info.ProcessesTotal,
			"avail_ram_mb": getAvailMemMB(),
			"depts":        list,
		})
	})
	mux.HandleFunc("GET /api/v3/ergo/inspect", func(w http.ResponseWriter, r *http.Request) {
		var arbState map[string]string
		if pid, err := node.ProcessPID(gen.Atom("memory_arbiter")); err == nil {
			arbState, _ = node.Inspect(pid)
		}
		deptsInspect := map[string]map[string]string{}
		for _, d := range allDepts {
			if pid, err := node.ProcessPID(gen.Atom(d.ID)); err == nil {
				if st, err := node.Inspect(pid); err == nil {
					deptsInspect[d.ID] = st
				}
			}
		}
		appInfo, _ := node.ApplicationInfo(gen.Atom("matryoshka_v3_app"))
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{
			"ok":             true,
			"application":    appInfo,
			"memory_arbiter": arbState,
			"dept_actors":    deptsInspect,
		})
	})
	mux.HandleFunc("POST /api/v3/dept/{id}/{op}", func(w http.ResponseWriter, r *http.Request) {
		id, op := r.PathValue("id"), r.PathValue("op")
		switch op {
		case "start":
			_ = node.Send(gen.Atom(id), MsgStart{ID: id})
		case "stop":
			_ = node.Send(gen.Atom(id), MsgStop{ID: id})
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "id": id, "op": op})
	})
	mux.HandleFunc("POST /api/v3/polygon", func(w http.ResponseWriter, r *http.Request) {
		var in struct {
			ID     string `json:"id"`
			Prompt string `json:"prompt"`
		}
		_ = json.NewDecoder(r.Body).Decode(&in)
		if in.ID == "" {
			in.ID = "dept_01_fast"
		}
		reply, ms := askDeptPolygon(in.ID, in.Prompt)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "id": in.ID, "reply": reply, "ms": ms, "avail_ram_mb": getAvailMemMB()})
	})
	mux.HandleFunc("POST /api/v3/pipeline", func(w http.ResponseWriter, r *http.Request) {
		var in struct {
			Prompt string   `json:"prompt"`
			Depts  []string `json:"depts"`
		}
		_ = json.NewDecoder(r.Body).Decode(&in)
		if len(in.Depts) == 0 {
			in.Depts = []string{"dept_01_fast", "dept_02_extract", "dept_03_granite", "dept_04_gemma", "dept_05_smollm", "dept_06_advisor"}
		}
		ctxText := in.Prompt
		steps := make([]map[string]any, 0, len(in.Depts))
		for _, id := range in.Depts {
			rep, ms := askDeptPolygon(id, ctxText)
			_ = node.Send(gen.Atom("memory_arbiter"), MsgSleepAll{Reason: "pipeline step done: " + id})
			steps = append(steps, map[string]any{"id": id, "reply": rep, "ms": ms})
			ctxText = in.Prompt + "\n[Результат " + id + "]: " + rep
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "steps": steps, "avail_ram_mb": getAvailMemMB()})
	})
	mux.HandleFunc("POST /api/v3/bridge/v2", func(w http.ResponseWriter, r *http.Request) {
		t0 := time.Now()
		_ = node.Send(gen.Atom("memory_arbiter"), MsgSleepAll{Reason: "bridge to v2"})
		var in struct {
			Prompt string `json:"prompt"`
		}
		_ = json.NewDecoder(r.Body).Decode(&in)
		cl := &http.Client{Timeout: 210 * time.Second, Transport: &http.Transport{Proxy: nil}}
		u := fmt.Sprintf("http://%d.%d.%d.%d:%d/api/space/ask", 127, 0, 0, 1, 8097)
		pl, _ := json.Marshal(map[string]any{"prompt": in.Prompt, "mode": "dialog"})
		resp, err := cl.Post(u, "application/json", bytes.NewReader(pl))
		if err != nil {
			w.Header().Set("Content-Type", "application/json; charset=utf-8")
			_ = json.NewEncoder(w).Encode(map[string]any{"ok": false, "reply": "Соседка v2 недоступна: " + err.Error(), "ms": time.Since(t0).Milliseconds()})
			return
		}
		defer resp.Body.Close()
		var out map[string]any
		_ = json.NewDecoder(resp.Body).Decode(&out)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "reply": fmt.Sprintf("%v", out["reply"]), "ms": time.Since(t0).Milliseconds()})
	})

	fmt.Printf("[Матрёшка 4.0] Полноценный Go-Комбайн '%s' (34 органа + Ergo 3.3.0 + Observer) запущен на :%d\n", cfg.NodeName, cfg.HTTPPort)
	registerBasesBridge(mux)
	neuro_carpet.RegisterCarpetRoutes(mux, baseMonolithDir())
	log.Fatal(http.ListenAndServe(fmt.Sprintf("127.0.0.1:%d", cfg.HTTPPort), mux))
}
