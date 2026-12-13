package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"net"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"time"
)

type DeptSpec struct {
	ID        string `json:"id"`
	Title     string `json:"title"`
	Role      string `json:"role"`
	HTTPPort  int    `json:"http_port"`
	LightPort int    `json:"light_port"`
	LLMPort   int    `json:"llm_port"`
	ModelFile string `json:"model_file"`
	Dir       string `json:"dir"`
}

type DeptState struct {
	Spec     DeptSpec `json:"spec"`
	Running  bool     `json:"running"`
	PID      int      `json:"pid"`
	LastResp string   `json:"last_resp"`
	LastMs   int64    `json:"last_ms"`
}

var allDepts = []DeptSpec{
	{"dept_01_fast", "1. Быстрый Диспетчер (LFM2.5-350M)", "fast_350m", 8201, 18201, 18301, "LFM2.5-350M-Q4_K_M.gguf", filepath.Join(deptsDir(), "dept_01_fast")},
	{"dept_02_extract", "2. Схемотехник JSON (LFM2-350M-Extract)", "extract_350m", 8202, 18202, 18302, "LFM2-350M-Extract-Q4_K_M.gguf", filepath.Join(deptsDir(), "dept_02_extract")},
	{"dept_03_granite", "3. Инженер API и 4D (IBM Granite-4.0-1B)", "granite_1b", 8203, 18203, 18303, "granite-4.0-1b-Q4_K_M.gguf", filepath.Join(deptsDir(), "dept_03_granite")},
	{"dept_04_gemma", "4. Русский Аналитик (Google Gemma-3-1B)", "gemma_1b", 8204, 18204, 18304, "gemma-3-1b-it-Q4_K_M.gguf", filepath.Join(deptsDir(), "dept_04_gemma")},
	{"dept_05_smollm", "5. САПР-Кодер OpenSCAD/TinyGo (SmolLM2-1.7B)", "smollm_1_7b", 8205, 18205, 18305, "smollm2-1.7b-instruct-q4_k_m.gguf", filepath.Join(deptsDir(), "dept_05_smollm")},
	{"dept_06_advisor", "6. Главный Советник (LFM2.5-1.2B)", "main_1.2b", 8206, 18206, 18306, "LFM2.5-1.2B-Instruct-Q4_K_M.gguf", filepath.Join(deptsDir(), "dept_06_advisor")},
	{"dept_07_reserve", "7. Резервный Отдел А (Запас)", "reserve_a", 8207, 18207, 18307, "Ожидает назначения модели", filepath.Join(deptsDir(), "dept_07_reserve")},
	{"dept_08_reserve", "8. Резервный Отдел Б (Запас)", "reserve_b", 8208, 18208, 18308, "Ожидает назначения модели", filepath.Join(deptsDir(), "dept_08_reserve")},
	{"dept_09_reserve", "9. Резервный Отдел В (Запас)", "reserve_c", 8209, 18209, 18309, "Ожидает назначения модели", filepath.Join(deptsDir(), "dept_09_reserve")},
	{"dept_10_reserve", "10. Резервный Отдел Г (Запас)", "reserve_d", 8210, 18210, 18310, "Ожидает назначения модели", filepath.Join(deptsDir(), "dept_10_reserve")},
}

var (
	hubMu      sync.RWMutex
	deptStates = map[string]*DeptState{}
	deptProcs  = map[string]*exec.Cmd{}
	lastLLMAt  time.Time
	// llmBusy — число запросов, которые прямо сейчас идут в модель.
	// Санитар памяти не имеет права гасить модель, пока счётчик больше нуля:
	// иначе он убивает генерацию на середине (так и терялся ответ COL).
	llmBusy int32
	// llmAt — когда каждый отдел последний раз работал. Усыпляем по-отдельности.
	llmAt = map[string]time.Time{}
)

func llmMarkBusy() { atomic.AddInt32(&llmBusy, 1) }

func llmMarkIdle(id string) {
	if atomic.AddInt32(&llmBusy, -1) < 0 {
		atomic.StoreInt32(&llmBusy, 0)
	}
	llmTouch(id)
}

func llmTouch(id string) {
	hubMu.Lock()
	llmAt[id] = time.Now()
	hubMu.Unlock()
}

func llmBusyCount() int32 { return atomic.LoadInt32(&llmBusy) }

func portOpen(port int) bool {
	if port <= 0 {
		return false
	}
	c, err := net.DialTimeout("tcp", fmt.Sprintf("127.0.0.1:%d", port), 200*time.Millisecond)
	if err != nil {
		return false
	}
	_ = c.Close()
	return true
}

func truncRunes(s string, n int) string {
	r := []rune(s)
	if len(r) <= n {
		return s
	}
	return string(r[:n]) + "…"
}

func getAvailMemMB() int64 {
	b, err := os.ReadFile("/proc/meminfo")
	if err != nil {
		return 0
	}
	for _, line := range strings.Split(string(b), "\n") {
		if strings.HasPrefix(line, "MemAvailable:") {
			fields := strings.Fields(line)
			if len(fields) >= 2 {
				kb, _ := strconv.ParseInt(fields[1], 10, 64)
				return kb / 1024
			}
		}
	}
	return 0
}

func sleepV3LLMs() { _ = exec.Command("pkill", "-f", "llama-server.*--port 183").Run() }

// sleepIdleLLMs гасит только те модели, которые реально простаивают дольше
// idleSec и в которые сейчас не идёт запрос. Возвращает список усыплённых.
func sleepIdleLLMs(idleSec int) []string {
	if llmBusyCount() > 0 {
		return nil
	}
	now := time.Now()
	var killed []string
	for _, d := range allDepts {
		if !portOpen(d.LLMPort) {
			continue
		}
		hubMu.Lock()
		t, seen := llmAt[d.ID]
		if !seen {
			// модель подняли в обход hub — даём ей полный срок жизни
			llmAt[d.ID] = now
			hubMu.Unlock()
			continue
		}
		hubMu.Unlock()
		if now.Sub(t) < time.Duration(idleSec)*time.Second {
			continue
		}
		_ = exec.Command("pkill", "-f", fmt.Sprintf("llama-server.*--port %d", d.LLMPort)).Run()
		hubMu.Lock()
		delete(llmAt, d.ID)
		hubMu.Unlock()
		killed = append(killed, d.ID)
	}
	return killed
}

func startDeptProc(id string) error {
	hubMu.Lock()
	defer hubMu.Unlock()
	st, ok := deptStates[id]
	if !ok {
		return fmt.Errorf("unknown dept: %s", id)
	}
	if st.Running && deptProcs[id] != nil && deptProcs[id].Process != nil {
		return nil
	}
	cmd := exec.Command(st.Spec.Dir + "/matryoshka_dept")
	cmd.Dir = st.Spec.Dir
	logPath := fmt.Sprintf("/tmp/opencode/v3_dept_%s.log", id)
	if lf, err := os.OpenFile(logPath, os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0644); err == nil {
		cmd.Stdout = lf
		cmd.Stderr = lf
	}
	if err := cmd.Start(); err != nil {
		return err
	}
	deptProcs[id] = cmd
	st.Running = true
	st.PID = cmd.Process.Pid
	llmAt[id] = time.Now()
	lastLLMAt = time.Now()
	orgBus.Emit("hub", "dept.start", map[string]any{"id": id, "port": st.Spec.HTTPPort, "llm_port": st.Spec.LLMPort, "model": st.Spec.ModelFile, "pid": st.PID})
	go func(deptID string, c *exec.Cmd) {
		_ = c.Wait()
		hubMu.Lock()
		if s, exists := deptStates[deptID]; exists && deptProcs[deptID] == c {
			s.Running = false
			s.PID = 0
		}
		hubMu.Unlock()
	}(id, cmd)
	return nil
}

func stopDeptProc(id string) {
	hubMu.Lock()
	defer hubMu.Unlock()
	if cmd, ok := deptProcs[id]; ok && cmd != nil && cmd.Process != nil {
		_ = cmd.Process.Kill()
	}
	if st, ok := deptStates[id]; ok {
		if st.Spec.LLMPort > 0 {
			_ = exec.Command("pkill", "-f", fmt.Sprintf("llama-server.*--port %d", st.Spec.LLMPort)).Run()
		}
		st.Running = false
		st.PID = 0
		orgBus.Emit("hub", "dept.stop", map[string]any{"id": id, "port": st.Spec.HTTPPort})
	}
}

// ensureDeptUp поднимает один отдел, вытесняя из ОЗУ остальные:
// в машине 7.4 ГБ и держать две модели одновременно нельзя.
func ensureDeptUp(id string) error {
	hubMu.RLock()
	var others []string
	for k, v := range deptStates {
		if k != id && v.Running {
			others = append(others, k)
		}
	}
	hubMu.RUnlock()
	for _, oid := range others {
		stopDeptProc(oid)
	}
	if len(others) > 0 {
		_ = exec.Command("pkill", "-f", "llama-server.*--port 183").Run()
		time.Sleep(300 * time.Millisecond)
	}
	return startDeptProc(id)
}

func askDeptPolygon(id, prompt string) (string, int64) {
	t0 := time.Now()
	llmMarkBusy()
	defer llmMarkIdle(id)
	orgBus.Emit("hub", "dept.ask", map[string]any{"id": id, "prompt": truncRunes(prompt, 240)})
	// Предохранитель ОЗУ: честное предупреждение до ухода тяжёлой модели в своп
	var minRam int64 = 500
	switch id {
	case "dept_03_granite", "dept_05_smollm":
		minRam = 1550
	case "dept_04_gemma", "dept_06_advisor":
		minRam = 1050
	}
	if avail := getAvailMemMB(); avail < minRam {
		msg := fmt.Sprintf("⚠️ Предохранитель ОЗУ Оркестранта: для %s требуется >= %d МБ свободной ОЗУ, сейчас доступно %d МБ (освободите ОЗУ/закройте лишние вкладки или перенаправьте задачу в dept_01_fast / dept_02_extract).", id, minRam, avail)
		hubMu.Lock()
		if st, ok := deptStates[id]; ok {
			st.LastResp = msg
			st.LastMs = time.Since(t0).Milliseconds()
		}
		hubMu.Unlock()
		return msg, time.Since(t0).Milliseconds()
	}
	if err := ensureDeptUp(id); err != nil {
		return "ошибка старта: " + err.Error(), 0
	}
	hubMu.RLock()
	st := deptStates[id]
	hubMu.RUnlock()
	cl := &http.Client{Timeout: 210 * time.Second, Transport: &http.Transport{Proxy: nil}}
	hURL := fmt.Sprintf("http://%d.%d.%d.%d:%d/health", 127, 0, 0, 1, st.Spec.HTTPPort)
	for i := 0; i < 40; i++ {
		if resp, err := cl.Get(hURL); err == nil {
			resp.Body.Close()
			if resp.StatusCode == 200 {
				break
			}
		}
		time.Sleep(250 * time.Millisecond)
	}
	aURL := fmt.Sprintf("http://%d.%d.%d.%d:%d/api/space/ask", 127, 0, 0, 1, st.Spec.HTTPPort)
	pl, _ := json.Marshal(map[string]any{"prompt": prompt, "mode": "dialog"})
	var resp *http.Response
	var err error
	for attempt := 0; attempt < 3; attempt++ {
		resp, err = cl.Post(aURL, "application/json", bytes.NewReader(pl))
		if err == nil {
			var tmp map[string]any
			_ = json.NewDecoder(resp.Body).Decode(&tmp)
			resp.Body.Close()
			rep := fmt.Sprintf("%v", tmp["reply"])
			if rep != "" && rep != "<nil>" && rep != "empty" && rep != "starting" {
				ms := time.Since(t0).Milliseconds()
				hubMu.Lock(); st.LastResp = rep; st.LastMs = ms; lastLLMAt = time.Now(); hubMu.Unlock()
				orgBus.Emit("hub", "dept.reply", map[string]any{"id": id, "ms": ms, "reply": truncRunes(rep, 300)})
				return rep, ms
			}
		}
		time.Sleep(3 * time.Second)
	}
	return "empty_after_warmup", time.Since(t0).Milliseconds()
	if false {
	if err != nil {
		return "ошибка запроса: " + err.Error(), time.Since(t0).Milliseconds()
	}
	defer resp.Body.Close()
	var out map[string]any
	_ = json.NewDecoder(resp.Body).Decode(&out)
	ms := time.Since(t0).Milliseconds()
	rep := fmt.Sprintf("%v", out["reply"])
	if rep == "" || rep == "<nil>" {
		b, _ := json.Marshal(out)
		rep = string(b)
	}
	hubMu.Lock()
	st.LastResp = rep
	st.LastMs = ms
	lastLLMAt = time.Now()
	hubMu.Unlock()
	return rep, ms
	}
	return "", 0
}

func writeReadinessReport() {
	var sb strings.Builder
	sb.WriteString("# ОТЧЁТ О ГОТОВНОСТИ — МАТРЁШКА v3 (1 + 10 на Ergo Framework)\n\n")
	sb.WriteString(fmt.Sprintf("- **Сформирован:** %s\n- **Доступно ОЗУ:** %d МБ\n", time.Now().Format("2006-01-02 15:04:05"), getAvailMemMB()))
	sb.WriteString("- **Оркестрант:** порт `8200` | **Мост v2:** порт `8097` | **NATS:** `4222` | **OpenObserve:** `5080`\n\n")
	sb.WriteString("| Отдел | HTTP / Двойник | Слоты LLM | Модель и специализация |\n|---|---|---|---|\n")
	for _, d := range allDepts {
		sb.WriteString(fmt.Sprintf("| `%s` | `:%d` / `:%d` | `:%d` | %s (`%s`) |\n", d.ID, d.HTTPPort, d.LightPort, d.LLMPort, d.Title, d.ModelFile))
	}
	_ = os.WriteFile(rootPath("ОТЧЕТ-ГОТОВНОСТИ-V3.md"), []byte(sb.String()), 0644)
}

func resolveCfgDir(dept string) string {
	if dept != "" && dept != "main_hub" {
		for _, d := range allDepts {
			if d.ID == dept { return d.Dir + "/configs" }
		}
	}
	return hubPath("configs")
}

func registerConfigsAPI(mux *http.ServeMux) {
	dir := hubPath("configs")
	mux.HandleFunc("GET /api/configs", func(w http.ResponseWriter, r *http.Request) {
		dir = resolveCfgDir(r.URL.Query().Get("dept"))
		entries, _ := os.ReadDir(dir)
		var files []string
		for _, e := range entries {
			if strings.HasSuffix(e.Name(), ".json") {
				files = append(files, e.Name())
			}
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "files": files})
	})
	mux.HandleFunc("GET /api/configs/{name}", func(w http.ResponseWriter, r *http.Request) {
		dir = resolveCfgDir(r.URL.Query().Get("dept")); name := r.PathValue("name")
		b, err := os.ReadFile(dir + "/" + name)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		if err != nil {
			_ = json.NewEncoder(w).Encode(map[string]any{"ok": false, "error": err.Error()})
			return
		}
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "name": name, "content": string(b)})
	})
	mux.HandleFunc("POST /api/configs/{name}", func(w http.ResponseWriter, r *http.Request) {
		dir = resolveCfgDir(r.URL.Query().Get("dept")); name := r.PathValue("name")
		var in struct{ Content string `json:"content"` }
		_ = json.NewDecoder(r.Body).Decode(&in)
		_ = os.WriteFile(dir+"/"+name, []byte(in.Content), 0644)
		if name != "space_llm.json" && name != "bases.json" {
			for _, d := range allDepts {
				_ = os.WriteFile(d.Dir+"/configs/"+name, []byte(in.Content), 0644)
			}
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "message": "Сохранено в Матрёшке v3 и во всех 10 отделах"})
	})
}

func registerObserverRuProxy(mux *http.ServeMux) {
	ruJS := `<script>(function(){
const D={"Info":"Сводка узла","Applications":"OTP-Приложения","Processes":"Процессы и Акторы","Events":"События (Pub/Sub)","Network":"Сеть и Кластер","Log":"Живой Журнал","Profiler":"Профилировщик","Tracing":"Трассировка","NODE CONFIG":"НАСТРОЙКИ УЗЛА","NODE RUNTIME":"СРЕДА ВЫПОЛНЕНИЯ","NODE":"УЗЕЛ","PROCESSES":"ПРОЦЕССЫ","REGISTRY":"РЕЕСТР ИМЁН","EVENTS":"СОБЫТИЯ","DELIVERY ERRORS":"ОШИБКИ ДОСТАВКИ","LOGGERS":"ЖУРНАЛЫ","TRACING":"ТРАССИРОВКА","Total / Running":"Всего / Активно","Zombie":"Зависшие (Zombie)","Spawned / Terminated":"Создано / Завершено","Spawn Failed":"Ошибки запуска","Names":"Имена (Atoms)","Aliases":"Псевдонимы","Published":"Опубликовано","Received":"Получено","Send Local":"Локально","Send Remote":"По сети","Goroutines":"Горутины","Heap Live":"Память кучи","GC Cycles":"Циклы сборки мусора","Log Level":"Уровень лога","Tracing Sampler":"Сэмплер трассировки"};
function tr(n){if(!n)return;if(n.nodeType===3){var t=n.nodeValue.trim();if(D[t])n.nodeValue=n.nodeValue.replace(t,D[t]);}else{for(var i=0;i<n.childNodes.length;i++)tr(n.childNodes[i]);}}
setInterval(function(){tr(document.body);},600);
})();</script>`
	mux.HandleFunc("/obs/", func(w http.ResponseWriter, r *http.Request) {
		sub := strings.TrimPrefix(r.URL.Path, "/obs")
		if sub == "" { sub = "/" }
		if r.URL.RawQuery != "" { sub += "?" + r.URL.RawQuery }
		target := fmt.Sprintf("http://%d.%d.%d.%d:%d%s", 127, 0, 0, 1, 9911, sub)
		req, _ := http.NewRequest(r.Method, target, r.Body)
		req.Header = r.Header.Clone()
		cl := &http.Client{Timeout: 0, Transport: &http.Transport{Proxy: nil}}
		resp, err := cl.Do(req)
		if err != nil { http.Error(w, err.Error(), 502); return }
		defer resp.Body.Close()
		for k, vv := range resp.Header {
			for _, v := range vv { w.Header().Add(k, v) }
		}
		ct := resp.Header.Get("Content-Type")
		if strings.Contains(ct, "text/html") {
			var buf bytes.Buffer
			_, _ = buf.ReadFrom(resp.Body)
			body := strings.Replace(buf.String(), "</body>", ruJS+"</body>", 1)
			w.Header().Del("Content-Length")
			_, _ = w.Write([]byte(body))
			return
		}
		w.WriteHeader(resp.StatusCode)
		if fl, ok := w.(http.Flusher); ok && strings.Contains(ct, "text/event-stream") {
			b := make([]byte, 1024)
			for {
				n, e := resp.Body.Read(b)
				if n > 0 { _, _ = w.Write(b[:n]); fl.Flush() }
				if e != nil { break }
			}
			return
		}
		var raw bytes.Buffer
		_, _ = raw.ReadFrom(resp.Body)
		_, _ = w.Write(raw.Bytes())
	})
}

