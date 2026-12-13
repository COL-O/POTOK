package main

import (
	"bufio"
	"bytes"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"time"
)

type ObserveEvent struct {
	Timestamp int64  `json:"_timestamp"`
	Time      string `json:"time"`
	Stream    string `json:"stream"`
	Canonical string `json:"canonical"`
	Level     string `json:"level"`
	TraceID   string `json:"trace_id"`
	Message   string `json:"message"`
	Metric    int64  `json:"duration_ms"`
}

var (
	obsMu        sync.RWMutex
	obsRing      = make([]ObserveEvent, 0, 600)
	obsAlerts    = make([]ObserveEvent, 0, 120)
	obsStreams   = map[string]int64{"traces": 0, "llm": 0, "roles": 0, "planning": 0, "db": 0, "logs": 0, "alerts": 0}
	obsCanonical = map[string]int64{
		"gokan_4d": 0, "dual_databases": 0, "mesh_and_voice": 0,
		"workshops_prod": 0, "llm_calls": 0, "models_carousel": 0, "drakon_flow": 0,
	}
	obsQueue      = make(chan ObserveEvent, 2048)
	obsBridgeOnce sync.Once
)

func getObserveWarnMs() int64 {
	var c struct {
		Warn int64 `json:"observe_warn_latency_ms"`
	}
	c.Warn = 35000
	if b, err := os.ReadFile(hubPath("configs", "system_voice.json")); err == nil {
		_ = json.Unmarshal(b, &c)
	}
	if c.Warn <= 0 {
		return 35000
	}
	return c.Warn
}

func o2StreamFor(stream string) string {
	switch stream {
	case "kan", "harmony", "symbiosis", "gokan", "gokan_4d":
		return "gokan_4d"
	case "db", "roles", "planning", "nativedb":
		return "dual_databases"
	case "voice", "mesh", "stt":
		return "mesh_and_voice"
	case "workshops", "workshop":
		return "workshops_prod"
	case "llm", "llm_calls":
		return "llm_calls"
	case "carousel", "models", "models_carousel":
		return "models_carousel"
	default:
		return "drakon_flow"
	}
}

func randHex(nBytes int) string {
	b := make([]byte, nBytes)
	_, _ = rand.Read(b)
	return hex.EncodeToString(b)
}

func recordObserve(stream, level, msg string, metric int64) {
	if stream == "" {
		stream = "logs"
	}
	if level == "" {
		level = "INFO"
	}
	now := time.Now()
	if metric > getObserveWarnMs() && level == "INFO" {
		level = "WARN"
	}
	canon := o2StreamFor(stream)
	ev := ObserveEvent{
		Timestamp: now.UnixMicro(),
		Time:      now.Format("2006-01-02 15:04:05"),
		Stream:    stream,
		Canonical: canon,
		Level:     level,
		TraceID:   randHex(16),
		Message:   msg,
		Metric:    metric,
	}
	obsMu.Lock()
	obsStreams[stream]++
	obsCanonical[canon]++
	if len(obsRing) >= 600 {
		obsRing = obsRing[1:]
	}
	obsRing = append(obsRing, ev)
	if level == "WARN" || level == "ERROR" || level == "ALERT" {
		if len(obsAlerts) >= 120 {
			obsAlerts = obsAlerts[1:]
		}
		obsAlerts = append(obsAlerts, ev)
	}
	obsMu.Unlock()

	startOpenObserveSync()
	select {
	case obsQueue <- ev:
	default:
	}
	if b, err := json.Marshal(ev); err == nil {
		_ = os.MkdirAll(hubPath("observe_data"), 0755)
		if f, err := os.OpenFile(filepath.Join(hubPath("observe_data"), canon+".ndjson"), os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0644); err == nil {
			_, _ = f.Write(append(b, '\n'))
			_ = f.Close()
		}
	}
}
func emitOpenObserveGenAITrace(agentName, modelName, prompt, reply string, durMs int64) {
	u, p := o2Creds()
	if u == "" {
		return
	}
	endNs := time.Now().UnixNano()
	startNs := endNs - durMs*1_000_000
	if startNs >= endNs {
		startNs = endNs - 10_000_000
	}
	inTok := int64(len([]rune(prompt))/3 + 1)
	outTok := int64(len([]rune(reply))/3 + 1)
	payload := map[string]any{
		"resourceSpans": []any{
			map[string]any{
				"resource": map[string]any{
					"attributes": []any{
						map[string]any{"key": "service.name", "value": map[string]any{"stringValue": "varanasi-matryoshka-v2"}},
					},
				},
				"scopeSpans": []any{
					map[string]any{
						"scope": map[string]any{"name": "drakon-4d-genai", "version": "2.0"},
						"spans": []any{
							map[string]any{
								"traceId":           randHex(16),
								"spanId":            randHex(8),
								"name":              "chat " + modelName,
								"kind":              3,
								"startTimeUnixNano": fmt.Sprintf("%d", startNs),
								"endTimeUnixNano":   fmt.Sprintf("%d", endNs),
								"attributes": []any{
									map[string]any{"key": "gen_ai.system", "value": map[string]any{"stringValue": "llama.cpp"}},
									map[string]any{"key": "gen_ai.operation.name", "value": map[string]any{"stringValue": "chat"}},
									map[string]any{"key": "gen_ai.agent.name", "value": map[string]any{"stringValue": agentName}},
									map[string]any{"key": "gen_ai.request.model", "value": map[string]any{"stringValue": modelName}},
									map[string]any{"key": "gen_ai.usage.input_tokens", "value": map[string]any{"intValue": inTok}},
									map[string]any{"key": "gen_ai.usage.output_tokens", "value": map[string]any{"intValue": outTok}},
									map[string]any{"key": "gen_ai.prompt", "value": map[string]any{"stringValue": prompt}},
									map[string]any{"key": "gen_ai.completion", "value": map[string]any{"stringValue": reply}},
								},
								"status": map[string]any{"code": 1},
							},
						},
					},
				},
			},
		},
	}
	b, _ := json.Marshal(payload)
	go func() {
		cl := &http.Client{Timeout: 4 * time.Second}
		req, err := http.NewRequest("POST", "http://127.0.0", bytes.NewReader(b))
		if err != nil {
			return
		}
		req.Header.Set("Content-Type", "application/json")
		req.SetBasicAuth(u, p)
		if resp, err := cl.Do(req); err == nil {
			_ = resp.Body.Close()
		}
	}()
}
func startOpenObserveSync() {
	obsBridgeOnce.Do(func() {
		go func() {
			cl := &http.Client{Timeout: 4 * time.Second}
			buf := make([]ObserveEvent, 0, 128)
			flush := func() {
				if len(buf) == 0 {
					return
				}
				u, p := o2Creds()
				if u == "" {
					buf = buf[:0]
					return
				}
				groups := map[string][]map[string]any{}
				for _, ev := range buf {
					groups[ev.Canonical] = append(groups[ev.Canonical], map[string]any{
						"_timestamp": ev.Timestamp, "time": ev.Time, "stream": ev.Stream,
						"organ": ev.Stream, "level": ev.Level, "trace_id": ev.TraceID,
						"message": ev.Message, "duration_ms": ev.Metric, "service_name": "varanasi-matryoshka-v2",
					})
				}
				for st, docs := range groups {
					b, _ := json.Marshal(docs)
					for _, org := range []string{"default", "amber"} {
						req, err := http.NewRequest("POST", "http://127.0.0"+org+"/"+st+"/_json", bytes.NewReader(b))
						if err != nil {
							continue
						}
						req.Header.Set("Content-Type", "application/json")
						req.SetBasicAuth(u, p)
						if resp, e := cl.Do(req); e == nil {
							_ = resp.Body.Close()
						}
					}
				}
				buf = buf[:0]
			}
			tick := time.NewTicker(30 * time.Second)
			defer tick.Stop()
			for {
				select {
				case ev := <-obsQueue:
					buf = append(buf, ev)
					if len(buf) >= 64 {
						flush()
					}
				case <-tick.C:
					flush()
				}
			}
		}()
	})
}

func buildObserveAIDigest() string {
	obsMu.RLock()
	defer obsMu.RUnlock()
	var sb strings.Builder
	sb.WriteString(fmt.Sprintf("Телеметрия OpenObserve (:5080): свободная RAM=%d МБ, алертов=%d. Потоки: ", getFreeMemMB(), len(obsAlerts)))
	for k, v := range obsCanonical {
		sb.WriteString(fmt.Sprintf("%s=%d; ", k, v))
	}
	start := len(obsRing) - 6
	if start < 0 {
		start = 0
	}
	sb.WriteString("Последние события: ")
	for i := start; i < len(obsRing); i++ {
		ev := obsRing[i]
		sb.WriteString(fmt.Sprintf("[%s/%s] %s (%dмс) | ", ev.Canonical, ev.Level, ev.Message, ev.Metric))
	}
	return sb.String()
}

func searchDiskStream(stream, qStr string, limit int) []ObserveEvent {
	var out []ObserveEvent
	f, err := os.Open(filepath.Join(hubPath("observe_data"), stream+".ndjson"))
	if err != nil {
		return out
	}
	defer f.Close()
	sc := bufio.NewScanner(f)
	for sc.Scan() {
		var ev ObserveEvent
		if json.Unmarshal(sc.Bytes(), &ev) == nil && (qStr == "" || strings.Contains(strings.ToLower(ev.Message), qStr)) {
			out = append(out, ev)
		}
	}
	if len(out) > limit {
		out = out[len(out)-limit:]
	}
	return out
}
func registerGoObserve(mux *http.ServeMux) {
	recordObserve("traces", "INFO", "Мост Go -> OpenObserve Enterprise (:5080 default + GenAI OTLP Traces) активен", 1)
	emitOpenObserveGenAITrace("Архитектор-Варанаси", "lfm2.5-1.2b-v2", "Инициализация контура наблюдаемости ИИ", "Контур OpenObserve GenAI OTLP подключён", 120)

	mux.HandleFunc("POST /api/observe/{stream}/_json", func(w http.ResponseWriter, r *http.Request) {
		st := r.PathValue("stream")
		raw, _ := io.ReadAll(r.Body)
		var batch []map[string]any
		if strings.HasPrefix(strings.TrimSpace(string(raw)), "{") {
			var one map[string]any
			if json.Unmarshal(raw, &one) == nil {
				batch = append(batch, one)
			}
		} else {
			_ = json.Unmarshal(raw, &batch)
		}
		for _, it := range batch {
			recordObserve(st, fmt.Sprintf("%v", it["level"]), fmt.Sprintf("%v", it["message"]), 0)
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"code": 200, "status": []any{map[string]any{"name": st, "successful": len(batch)}}})
	})

	mux.HandleFunc("GET /api/observe/ai_digest", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "digest": buildObserveAIDigest()})
	})

	mux.HandleFunc("POST /api/observe/ai_diagnose", func(w http.ResponseWriter, r *http.Request) {
		digest := buildObserveAIDigest()
		t0 := time.Now()
		prompt := "Проанализируй живые потоки OpenObserve и кратко ответь на русском: 1) здоровье системы и RAM, 2) активность моделей и 4D-потоков, 3) узкие места.\n" + digest
		reply := cleanReply(askEngine(18091, "lfm2.5-1.2b-v2",
			"Ты Главный Советник ДРАКОН-4D и инженер наблюдаемости.",
			prompt, 260, 0.15, 1.05))
		ms := time.Since(t0).Milliseconds()
		if strings.TrimSpace(reply) == "" {
			reply = "Сводка OpenObserve: " + digest
		}
		recordObserve("llm_calls", "INFO", fmt.Sprintf("Диагностика OpenObserve от LFM2.5 (%d мс)", ms), ms)
		emitOpenObserveGenAITrace("Главный-Советник-ДРАКОН", "lfm2.5-1.2b-v2", prompt, reply, ms)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "reply": reply, "duration_ms": ms})
	})

	mux.HandleFunc("GET /api/observe/live", func(w http.ResponseWriter, r *http.Request) {
		st := r.URL.Query().Get("stream")
		qStr := strings.ToLower(r.URL.Query().Get("q"))
		var out []ObserveEvent
		if r.URL.Query().Get("deep") == "1" && st != "" {
			out = searchDiskStream(st, qStr, 120)
		} else {
			obsMu.RLock()
			for _, e := range obsRing {
				if (st == "" || e.Stream == st || e.Canonical == st) && (qStr == "" || strings.Contains(strings.ToLower(e.Message), qStr)) {
					out = append(out, e)
				}
			}
			obsMu.RUnlock()
		}
		obsMu.RLock()
		bEv, _ := json.Marshal(out)
		bSt, _ := json.Marshal(obsStreams)
		bCan, _ := json.Marshal(obsCanonical)
		bAl, _ := json.Marshal(obsAlerts)
		obsMu.RUnlock()
		bPlan, _ := json.Marshal([]any{map[string]any{"status": "OK"}, map[string]any{"status": "OK"}, map[string]any{"result": dbGetTable("planning/core", "plan_roles")}, map[string]any{"result": dbGetTable("planning/core", "plan_methods")}})
		var buf bytes.Buffer
		buf.WriteString(fmt.Sprintf(`{"ok":true,"org":"varanasi","free_ram_mb":%d,"streams_count":%s,"canonical_counts":%s,"alerts":%s,"events":%s,"planning_db":%s}`,
			getFreeMemMB(), string(bSt), string(bCan), string(bAl), string(bEv), string(bPlan)))
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_, _ = w.Write(buf.Bytes())
	})

	mux.HandleFunc("GET /ui/observe.js", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/javascript; charset=utf-8")
		http.ServeFile(w, r, hubPath("configs", "observe_ui.js"))
	})

	mux.HandleFunc("GET /ui/observe", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		http.ServeFile(w, r, hubPath("configs", "observe_ui.html"))
	})
}

func newTraceID() string {
	return fmt.Sprintf("tr-%x", time.Now().UnixNano())
}
