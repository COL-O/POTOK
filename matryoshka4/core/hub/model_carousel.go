package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"os/exec"
	"strings"
	"sync"
	"time"
)

type ModelRoleSpec struct {
	Role      string `json:"role"`
	Title     string `json:"title"`
	ModelPath string `json:"model_path"`
	RamEstMB  int    `json:"ram_est_mb"`
}
type CarouselStatus struct {
	ActiveRole string          `json:"active_role"`
	Sleeping   bool            `json:"sleeping"`
	ShiftMins  int             `json:"shift_mins"`
	SleepAt    string          `json:"sleep_at"`
	LastCycle  string          `json:"last_cycle"`
	Roles      []ModelRoleSpec `json:"roles"`
}

var (
	carMu        sync.Mutex
	carActive    = "main_1.2b"
	carSleeping  = false
	carShiftEnds time.Time
	carLastLog   = "Гибридный режим: импульс + удержание смены 20 мин"
	carCmd       *exec.Cmd
)

func getCarouselRoles() []ModelRoleSpec {
	return []ModelRoleSpec{
		{Role: "fast_350m", Title: "1. Быстрый Диспетчер (LFM2.5-350M)", ModelPath: "/opt/society/models/LFM2.5-350M-Q4_K_M.gguf", RamEstMB: 260},
		{Role: "extract_350m", Title: "2. Профильный Схемотехник JSON (LFM2-350M-Extract)", ModelPath: "/opt/society/models/LFM2-350M-Extract-Q4_K_M.gguf", RamEstMB: 260},
		{Role: "granite_1b", Title: "3. Инженер API и 4D-Структур (IBM Granite-4.0-1B)", ModelPath: "/opt/society/models/granite-4.0-1b-Q4_K_M.gguf", RamEstMB: 980},
		{Role: "gemma_1b", Title: "4. Русский Аналитик Знаний (Google Gemma-3-1B)", ModelPath: "/opt/society/models/gemma-3-1b-it-Q4_K_M.gguf", RamEstMB: 770},
		{Role: "smollm_1_7b", Title: "5. САПР-Кодер и Расчётчик (SmolLM2-1.7B)", ModelPath: "/opt/society/models/smollm2-1.7b-instruct-q4_k_m.gguf", RamEstMB: 1010},
		{Role: "main_1.2b", Title: "6. Главный Советник-Сборщик (LFM2.5-1.2B)", ModelPath: "/opt/society/models/LFM2.5-1.2B-Instruct-Q4_K_M.gguf", RamEstMB: 740},
	}
}

func rolePromptGuide(role string) (string, string, int) {
	switch role {
	case "fast_350m":
		return "Ты Быстрый Диспетчер ДРАКОН-4D.", "Определи главную цель, нужные базы (amber/society или polyana_2/base) и 1 приоритетный шаг.", 140
	case "extract_350m":
		return "Ты Профильный Схемотехник JSON ДРАКОН-4D.", `Извлеки строго JSON со структурой {"uzel":"...","dopusk":"...","ceh":"..."} из фактов.`, 110
	case "granite_1b":
		return "Ты Инженер API, SQL и 4D-архитектуры COL (Со-Ло 4D).", "Спроектируй структуру ярусов ДРАКОН-4D, проверки условий и параметры для OpenObserve и CozoDB.", 240
	case "gemma_1b":
		return "Ты Русскоязычный Аналитик знаний организма Варанаси.", "Сверь задачу с фактами обеих баз знаний и сформулируй ясный, грамотный анализ на русском языке.", 240
	case "smollm_1_7b":
		return "Ты САПР-Кодер (OpenSCAD / TinyGo) и инженер-расчётчик.", "Напиши точные формулы, допуски или параметрический фрагмент OpenSCAD/кода по задаче.", 260
	default:
		return "Ты Главный Советник ДРАКОН-4D и руководитель коллектива.", "Собери итоги всех предыдущих этапов очереди в единое чёткое инженерное решение.", 320
	}
}

func runModelsPipeline(topic string, queue []string, sleepAfter bool) map[string]any {
	carMu.Lock()
	defer carMu.Unlock()
	t0 := time.Now()
	if strings.TrimSpace(topic) == "" {
		topic = "Проектирование и настройка узлов проекта Матрёшка v2"
	}
	if len(queue) == 0 {
		queue = []string{"fast_350m", "extract_350m", "granite_1b", "gemma_1b", "smollm_1_7b", "main_1.2b"}
	}
	var stageLogs []map[string]any
	var prevSummary strings.Builder
	for idx, role := range queue {
		isLast := idx == len(queue)-1
		hold := 0
		if isLast && !sleepAfter {
			hold = 20
		}
		spec, ok := wakeModelRole(role, hold)
		if !ok {
			stageLogs = append(stageLogs, map[string]any{"step": idx + 1, "role": role, "ok": false, "reply": "модель не поднялась"})
			continue
		}
		tStep := time.Now()
		ctx := knowledgeBrief(topic)
		sysRole, taskGuide, maxTok := rolePromptGuide(role)
		usr := fmt.Sprintf("Задача коллектива: %s\nЭтап %d из %d: %s\nИтоги предыдущих этапов:\n%s\n\nПамять проекта:\n%s",
			topic, idx+1, len(queue), taskGuide, truncateRunes(prevSummary.String(), 600), truncateRunes(ctx, 700))
		ans := cleanReply(askEngine(18091, "lfm2.5-1.2b-v2", sysRole+" "+buildObserveAIDigest(), usr, maxTok, 0.15, 1.05))
		dur := time.Since(tStep).Milliseconds()
		logLLMCall(role, spec.ModelPath, topic, ans, len(ctx), dur)
		emitOpenObserveGenAITrace(spec.Title, role, usr, ans, dur)
		pushToOpenObserve("models_carousel", map[string]any{"stage": idx + 1, "role": role, "title": spec.Title, "reply": ans, "duration_ms": dur, "ts": time.Now().Unix()})
		stageLogs = append(stageLogs, map[string]any{"step": idx + 1, "role": role, "title": spec.Title, "ok": true, "duration_ms": dur, "reply": ans})
		prevSummary.WriteString(fmt.Sprintf("[%s]: %s\n", spec.Title, truncateRunes(ans, 220)))
		if !isLast || sleepAfter {
			sleepPort18091()
		}
	}
	finalText := prevSummary.String()
	dbUpsertNS("amber/society", "thought_node", fmt.Sprintf("pipe_%d", time.Now().Unix()%100000), map[string]any{
		"title": "Конвейер коллектива (6 моделей): " + truncateRunes(topic, 80), "text": finalText, "ts": time.Now().Unix(),
	})
	carLastLog = fmt.Sprintf("Конвейер из %d этапов завершён за %d мс", len(queue), time.Since(t0).Milliseconds())
	return map[string]any{"ok": true, "summary": carLastLog, "stages": stageLogs, "free_ram_mb": getFreeMemMB()}
}

// o2Creds читает логин/пароль OpenObserve из локального секрета.
// Раньше здесь были захардкоженные креды и адрес "127.0.0" — приём не работал.
func o2Creds() (string, string) {
	b, err := os.ReadFile("/home/colo/.config/domovoy/secrets/openobserve-root.txt")
	if err != nil {
		return "", ""
	}
	ln := strings.Split(strings.TrimSpace(string(b)), "\n")
	if len(ln) < 2 {
		return "", ""
	}
	return strings.TrimSpace(ln[0]), strings.TrimSpace(ln[1])
}

func pushToOpenObserve(stream string, doc map[string]any) {
	b, _ := json.Marshal([]map[string]any{doc})
	cl := &http.Client{Timeout: 2 * time.Second}
	u := "http://127.0.0.1:5080/api/amber/" + stream + "/_json"
	req, err := http.NewRequest("POST", u, bytes.NewReader(b))
	if err == nil {
		req.Header.Set("Content-Type", "application/json")
		if uu, pp := o2Creds(); uu != "" {
			req.SetBasicAuth(uu, pp)
		}
		if resp, e2 := cl.Do(req); e2 == nil {
			_ = resp.Body.Close()
		}
	}
}
func sleepPort18091() {
	_ = exec.Command("systemctl", "stop", "varanasi-v2-brain-llm", "varanasi-carousel-llm").Run()
	_ = exec.Command("systemctl", "reset-failed", "varanasi-carousel-llm").Run()
	if carCmd != nil && carCmd.Process != nil {
		_ = carCmd.Process.Kill()
		_, _ = carCmd.Process.Wait()
		carCmd = nil
	}
	time.Sleep(400 * time.Millisecond)
	carSleeping = true
	carActive = "none (сон 0 МБ ОЗУ)"
	carShiftEnds = time.Time{}
}

func wakeModelRole(role string, holdMins int) (ModelRoleSpec, bool) {
	var spec ModelRoleSpec
	for _, r := range getCarouselRoles() {
		if r.Role == role {
			spec = r
		}
	}
	if spec.Role == "" {
		return spec, false
	}
	sleepPort18091()
	if _, err := os.Stat(spec.ModelPath); err != nil {
		return spec, false
	}
	cmd := exec.Command("systemd-run", "--unit=varanasi-carousel-llm", "--collect", "/opt/society/bin/llama-server", "-m", spec.ModelPath, "--alias", "lfm2.5-1.2b-v2", "--host", "127.0.0.1", "--port", "18091", "-c", "2048", "-t", "3", "--parallel", "1", "--jinja", "-fa", "off", "--no-webui", "--temp", "0.10", "--top-k", "50", "--min-p", "0.1", "--repeat-penalty", "1.05")
	cmd.Env = append(os.Environ(), "LD_LIBRARY_PATH=/opt/society/bin")
	if err := cmd.Start(); err != nil {
		return spec, false
	}
	carCmd = cmd
	cl := &http.Client{Timeout: 2500 * time.Millisecond, Transport: &http.Transport{Proxy: nil}}
	ok := false
	for i := 0; i < 85; i++ {
		if resp, err := cl.Get(fmt.Sprintf("http://%d.%d.%d.%d:18301/health", 127, 0, 0, 1)); err == nil {
			_ = resp.Body.Close()
			if resp.StatusCode == 200 {
				time.Sleep(1200 * time.Millisecond)
				ok = true
				break
			}
		}
		time.Sleep(300 * time.Millisecond)
	}
	if ok {
		time.Sleep(2 * time.Second)
		carSleeping = false
		carActive = spec.Role
		if holdMins > 0 {
			carShiftEnds = time.Now().Add(time.Duration(holdMins) * time.Minute)
		}
	}
	return spec, ok
}

// knowledgeBrief — «память» модели перед ответом: смысловой поиск по обеим
// базам (312D-Толмачи), созревшие узлы CozoDB 4D и последние события организма.
// Раньше модель получала только тему и отвечала «из головы».
func knowledgeBrief(topic string) string {
	if strings.TrimSpace(topic) == "" {
		return ""
	}
	var b strings.Builder
	if hits := coreDB.SemanticSearch(topic, 5); len(hits) > 0 {
		b.WriteString("ФАКТЫ ИЗ БАЗ (312D, amber/society + polyana_2/base):\n")
		for i, h := range hits {
			if i >= 5 {
				break
			}
			t := strings.TrimSpace(fmt.Sprint(h["title"]))
			txt := strings.TrimSpace(fmt.Sprint(h["text"]))
			if len([]rune(txt)) > 200 {
				txt = string([]rune(txt)[:200]) + "…"
			}
			b.WriteString(fmt.Sprintf("- %s: %s\n", t, txt))
		}
	}
	if cozo4D.ready {
		if res, err := cozo4D.runQ(`?[node_id, title, prop_ok] := *node_slot{node_id, slot: 0, title, prop_ok @ 'NOW'}`, nil); err == nil && len(res.Rows) > 0 {
			b.WriteString("УЗЛЫ 4D-ПЛОСКОСТИ (CozoDB):\n")
			for i, r := range res.Rows {
				if i >= 6 {
					break
				}
				st := "плавление"
				if rowBool(r, 2) {
					st = "УРА"
				}
				b.WriteString(fmt.Sprintf("- %s [%s]\n", rowStr(r, 1), st))
			}
		}
	}
	obsMu.RLock()
	var evs []string
	for i := len(obsRing) - 1; i >= 0 && len(evs) < 4; i-- {
		e := obsRing[i]
		if e.Level == "ERROR" || e.Level == "ALERT" {
			evs = append(evs, e.Time+" "+e.Stream+": "+e.Message)
		}
	}
	obsMu.RUnlock()
	if len(evs) > 0 {
		b.WriteString("ТРЕВОГИ ОРГАНИЗМА:\n")
		for _, e := range evs {
			b.WriteString("- " + e + "\n")
		}
	}
	return b.String()
}

// logLLMCall — каждый вызов модели в OpenObserve (поток llm_calls).
func logLLMCall(role, model, prompt, reply string, ctxChars int, ms int64) {
	pushToOpenObserve("llm_calls", map[string]any{
		"role": role, "model": model, "prompt": prompt, "reply": reply,
		"context_chars": ctxChars, "duration_ms": ms, "ts": time.Now().Unix(),
	})
	recordObserve("llm", "INFO", fmt.Sprintf("LLM %s: %d симв. контекста, %d мс", role, ctxChars, ms), ms)
}

func truncateRunes(s string, n int) string {
	r := []rune(s)
	if len(r) <= n {
		return s
	}
	return string(r[:n]) + "…"
}

func runFullCarouselCycle(topic string, sleepAfter bool) map[string]any {
	carMu.Lock()
	defer carMu.Unlock()
	t0 := time.Now()
	if topic == "" {
		topic = "Сводный обзор задач Базы 1 (amber/society) и Базы 2 (polyana_2/base)"
	}
	steps := []string{}
	if s1, ok := wakeModelRole("fast_350m", 0); ok {
		t1 := time.Now()
		ctx := knowledgeBrief(topic)
		usr1 := fmt.Sprintf("Тема: %s\n\n%s\nЗадача: выдели 1 главный приоритет. Опирайся на факты выше; если фактов нет — так и скажи.", topic, ctx)
		r1 := cleanReply(askEngine(18091, "lfm2.5-1.2b-v2", "Ты быстрый диспетчер ДРАКОН-4D. Отвечай кратко, по фактам из памяти. "+buildObserveAIDigest(), usr1, 160, 0.10, 1.05))
		logLLMCall("fast_350m", s1.ModelPath, topic, r1, len(ctx), time.Since(t1).Milliseconds())
		msg1 := fmt.Sprintf("%s -> %s", s1.Title, r1)
		steps = append(steps, msg1)
		recordObserve("carousel", "INFO", msg1, 0)
		emitOpenObserveGenAITrace("Быстрый-Диспетчер-ДРАКОН", "lfm2.5-1.2b-v2", usr1, r1, 450)
		pushToOpenObserve("models_carousel", map[string]any{"role": "fast_350m", "reply": r1, "topic": topic, "ts": time.Now().Unix()})
		sleepPort18091()
	}
	if s2, ok := wakeModelRole("extract_350m", 0); ok {
		t2 := time.Now()
		ctx := knowledgeBrief(topic)
		usr2 := fmt.Sprintf("Тема: %s\n\n%s\nИзвлеки 3 поля строго по примеру. Пример: {\"vhod\":\"узел\",\"proverka\":\"допуск ОК\",\"ceh\":\"сборка\"}. Ответ:", topic, ctx)
		r2 := cleanReply(askEngine(18091, "lfm2.5-1.2b-v2", "Ты профильный схемотехник ДРАКОН-4D. Бери значения только из фактов памяти.", usr2, 85, 0.10, 1.25))
		logLLMCall("extract_350m", s2.ModelPath, topic, r2, len(ctx), time.Since(t2).Milliseconds())
		msg2 := fmt.Sprintf("%s -> %s", s2.Title, r2)
		steps = append(steps, msg2)
		recordObserve("carousel", "INFO", msg2, 0)
		emitOpenObserveGenAITrace("Профильный-Схемотехник-ДРАКОН", "lfm2.5-1.2b-v2", usr2, r2, 380)
		pushToOpenObserve("models_carousel", map[string]any{"role": "extract_350m", "reply": r2, "topic": topic, "ts": time.Now().Unix()})
		sleepPort18091()
	}
	hold := 20
	if sleepAfter {
		hold = 0
	}
	if s3, ok := wakeModelRole("main_1.2b", hold); ok {
		t3 := time.Now()
		ctx := knowledgeBrief(topic)
		usr3 := fmt.Sprintf("Тема: %s\nИтоги младших смен: %v\n\n%s\nЗадача: обобщи в 1 ясное решение с опорой на факты.", topic, steps, ctx)
		r3 := cleanReply(askEngine(18091, "lfm2.5-1.2b-v2", "Ты Главный Советник ДРАКОН-4D. Используй факты памяти, итоги смен и живую телеметрию: "+buildObserveAIDigest(), usr3, 320, 0.15, 1.05))
		logLLMCall("main_1.2b", s3.ModelPath, topic, r3, len(ctx), time.Since(t3).Milliseconds())
		msg3 := fmt.Sprintf("%s -> %s", s3.Title, r3)
		steps = append(steps, msg3)
		recordObserve("carousel", "INFO", msg3, 0)
		emitOpenObserveGenAITrace("Главный-Советник-ДРАКОН", "lfm2.5-1.2b-v2", usr3, r3, 820)
		pushToOpenObserve("models_carousel", map[string]any{"role": "main_1.2b", "reply": r3, "topic": topic, "ts": time.Now().Unix()})
		dbUpsertNS("amber/society", "thought_node", fmt.Sprintf("car_%d", time.Now().Unix()%100000), map[string]any{"title": "Карусель Liquid AI: " + topic, "text": r3, "ts": time.Now().Unix()})
		if sleepAfter {
			sleepPort18091()
		}
	}
	carLastLog = fmt.Sprintf("Цикл 3 моделей завершён за %d мс (сон=%v)", time.Since(t0).Milliseconds(), sleepAfter)
	return map[string]any{"ok": true, "summary": carLastLog, "steps": steps, "sleeping": carSleeping, "free_ram_mb": getFreeMemMB()}
}
func registerModelCarousel(mux *http.ServeMux) {
	go func() {
		for range time.Tick(30 * time.Second) {
			carMu.Lock()
			if !carSleeping && !carShiftEnds.IsZero() && time.Now().After(carShiftEnds) {
				sleepPort18091()
				recordObserve("carousel", "INFO", "Авто-сон после 20-минутной смены (0 МБ ОЗУ)", 0)
			}
			carMu.Unlock()
		}
	}()
	mux.HandleFunc("GET /api/models/carousel/status", func(w http.ResponseWriter, r *http.Request) {
		carMu.Lock()
		slAt := ""
		if !carShiftEnds.IsZero() {
			slAt = carShiftEnds.Format("15:04:05")
		}
		st := CarouselStatus{ActiveRole: carActive, Sleeping: carSleeping, ShiftMins: 20, SleepAt: slAt, LastCycle: carLastLog, Roles: getCarouselRoles()}
		carMu.Unlock()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(st)
	})
	mux.HandleFunc("POST /api/models/pipeline", func(w http.ResponseWriter, r *http.Request) {
		var req struct {
			Topic      string   `json:"topic"`
			Roles      []string `json:"roles"`
			SleepAfter bool     `json:"sleep_after"`
		}
		_ = json.NewDecoder(r.Body).Decode(&req)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(runModelsPipeline(req.Topic, req.Roles, req.SleepAfter))
	})
	mux.HandleFunc("POST /api/models/carousel/cycle", func(w http.ResponseWriter, r *http.Request) {
		var req struct {
			Topic      string `json:"topic"`
			SleepAfter bool   `json:"sleep_after"`
		}
		_ = json.NewDecoder(r.Body).Decode(&req)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(runFullCarouselCycle(req.Topic, req.SleepAfter))
	})
	// Вопрос модели с памятью: retrieval по обеим базам + CozoDB + события,
	// запись вызова в llm_calls и (по умолчанию) сохранение урока в Базу №2.
	mux.HandleFunc("POST /api/models/ask", func(w http.ResponseWriter, r *http.Request) {
		var req struct {
			Question string `json:"question"`
			Role     string `json:"role"`
			Learn    *bool  `json:"learn"`
		}
		_ = json.NewDecoder(r.Body).Decode(&req)
		if strings.TrimSpace(req.Question) == "" {
			http.Error(w, "question required", 400)
			return
		}
		if req.Role == "" {
			req.Role = "main_1.2b"
		}
		learn := true
		if req.Learn != nil {
			learn = *req.Learn
		}
		spec, ok := wakeModelRole(req.Role, 5)
		if !ok {
			w.Header().Set("Content-Type", "application/json; charset=utf-8")
			_ = json.NewEncoder(w).Encode(map[string]any{"ok": false, "error": "модель не поднялась", "role": req.Role})
			return
		}
		t0 := time.Now()
		ctx := knowledgeBrief(req.Question)
		usr := fmt.Sprintf("Вопрос: %s\n\n%s\nОтветь по фактам. Если данных нет — скажи «нет данных».", req.Question, ctx)
		ans := cleanReply(askEngine(18091, "lfm2.5-1.2b-v2", "Ты советник ДРАКОН-4D организма Варанаси. Отвечай кратко по фактам памяти и живой телеметрии: "+buildObserveAIDigest(), usr, 400, 0.15, 1.05))
		ms := time.Since(t0).Milliseconds()
		logLLMCall(req.Role, spec.ModelPath, req.Question, ans, len(ctx), ms)
		if learn && ans != "" && ans != "wait_engine" {
			id := fmt.Sprintf("qa_%d", time.Now().UnixNano()%1000000000)
			dbUpsertNS("polyana_2/base", "model_learning", id, map[string]any{
				"id": "model_learning:" + id, "title": "Урок модели: " + truncateRunes(req.Question, 90),
				"text": "Вопрос: " + req.Question + "\nОтвет (" + req.Role + "): " + ans,
				"role": req.Role, "ts": time.Now().Unix(),
			})
			go func() { coreDB.IndexAllVectors() }()
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "role": req.Role, "answer": ans, "context_chars": len(ctx), "duration_ms": ms, "learned": learn})
	})

	mux.HandleFunc("POST /api/models/carousel/sleep", func(w http.ResponseWriter, r *http.Request) {
		carMu.Lock()
		sleepPort18091()
		carMu.Unlock()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "sleeping": true, "free_ram_mb": getFreeMemMB()})
	})
}
