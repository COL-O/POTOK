package main

// team_collective.go — коллектив моделей Матрёшки-3 как единый организм.
//
// Роли распределены по сильным сторонам моделей, а не по номерам:
//   01 LFM2.5-350M      — диспетчер/роутер (быстро, дёшево, только классификация)
//   02 LFM2-350M-Extract— схемотехник (строгий JSON, сущности, таблицы)
//   03 Granite-4.0-1B   — инженер (SQL, API, структуры, Cozo Datalog)
//   04 Gemma-3-1B-it    — русский аналитик (лучший русский среди малых)
//   05 SmolLM2-1.7B     — САПР-кодер (OpenSCAD, TinyGo, код)
//   06 LFM2.5-1.2B      — советник/арбитр (синтез, план, контроль)
//
// Конвейер коллектива: диспетчер -> схемотехник -> (инженер | САПР) -> аналитик -> советник.
// Каждый шаг получает сводку COL-образа (общий образный язык) и публикуется в шину.

import (
	"encoding/json"
	"fmt"
	"net/http"
	"strings"
	"time"
)

type TeamMember struct {
	ID       string `json:"id"`
	Title    string `json:"title"`
	Model    string `json:"model"`
	SizeMB   int    `json:"size_mb"`
	Role     string `json:"role"`
	Tier     string `json:"tier"`
	Strength string `json:"strength"`
	Weakness string `json:"weakness"`
	Adequacy string `json:"adequacy"`
}

var teamRoster = []TeamMember{
	{"dept_01_fast", "Быстрый Диспетчер ДРАКОН-4D", "LFM2.5-350M-Q4_K_M", 229, "router", "вход",
		"мгновенная классификация задачи и выбор ветки", "слабый русский, короткая память — не давать сложный синтез",
		"адекватен как роутер, не годится как автор текста"},
	{"dept_02_extract", "Схемотехник JSON и Выжимки", "LFM2-350M-Extract-Q4_K_M", 229, "extractor", "обработка",
		"строгий JSON, извлечение сущностей, таблиц и полей", "слабый свободный диалог",
		"адекватен как парсер структуры"},
	{"dept_03_granite", "Инженер API, SQL и 4D-Структур", "granite-4.0-1b-Q4_K_M", 1024, "engineer", "инженерия",
		"SQL, Datalog для CozoDB, API-контракты, tool-calling", "русский слабее английского",
		"адекватен как инженер структур и запросов"},
	{"dept_04_gemma", "Русский Аналитик Знаний", "gemma-3-1b-it-Q4_K_M", 806, "analyst", "смысл",
		"лучший русский среди малых, связное объяснение, анализ базы", "медленнее 350M",
		"адекватен как толкователь смысла и русского текста"},
	{"dept_05_smollm", "САПР-Кодер OpenSCAD и TinyGo", "smollm2-1.7b-instruct-q4_k_m", 1056, "cad_coder", "инженерия",
		"код OpenSCAD, прошивки TinyGo, геометрия", "англоязычная, тяжёлая по ОЗУ",
		"адекватен как генератор кода и геометрии"},
	{"dept_06_advisor", "Главный Советник и Контролёр", "LFM2.5-1.2B-Instruct-Q4_K_M", 731, "advisor", "синтез",
		"синтез решения, план, контроль коллектива", "не тянет точные расчёты без опоры базы",
		"адекватен как арбитр и автор итогового плана"},
}

func teamMemberByID(id string) (TeamMember, bool) {
	for _, m := range teamRoster {
		if m.ID == id {
			return m, true
		}
	}
	return TeamMember{}, false
}

// colBrief — краткая сводка общего COL-образа (образного языка ДРАКОН-4D),
// которую получает каждая модель коллектива.
func colBrief() string {
	colEngine.mu.RLock()
	defer colEngine.mu.RUnlock()
	if len(colEngine.order) == 0 {
		return "COL: поле пусто"
	}
	star := ""
	maxTier := 1
	for _, id := range colEngine.order {
		n := colEngine.nodes[id]
		if n == nil {
			continue
		}
		if n.Tier > maxTier {
			maxTier = n.Tier
		}
		if n.Kind == "star" || n.Kind == "conglomerate" {
			star = n.Title
		}
	}
	return fmt.Sprintf("COL: узлов %d, ярусов %d, вершина %q, связей %d", len(colEngine.order), maxTier, star, len(colEngine.edges))
}

func registerTeamCollective(mux *http.ServeMux) {
	mux.HandleFunc("GET /api/v3/team", func(w http.ResponseWriter, r *http.Request) {
		hubMu.RLock()
		running := map[string]bool{}
		for id, st := range deptStates {
			running[id] = st.Running
		}
		hubMu.RUnlock()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{
			"ok": true, "col_brief": colBrief(), "members": teamRoster, "running": running,
			"chain": []string{"dept_01_fast", "dept_02_extract", "dept_04_gemma", "dept_06_advisor"},
		})
	})

	mux.HandleFunc("POST /api/v3/team/run", func(w http.ResponseWriter, r *http.Request) {
		var in struct {
			Task  string   `json:"task"`
			Chain []string `json:"chain"`
		}
		_ = json.NewDecoder(r.Body).Decode(&in)
		task := strings.TrimSpace(in.Task)
		if task == "" {
			http.Error(w, "task required", 400)
			return
		}
		chain := in.Chain
		if len(chain) == 0 {
			chain = []string{"dept_01_fast", "dept_02_extract", "dept_04_gemma", "dept_06_advisor"}
		}
		brief := colBrief()
		orgBus.Emit("hub", "team.run", map[string]any{"task": truncRunes(task, 240), "chain": chain, "col": brief})

		t0 := time.Now()
		context := task
		steps := make([]map[string]any, 0, len(chain))
		for _, id := range chain {
			m, ok := teamMemberByID(id)
			if !ok {
				steps = append(steps, map[string]any{"id": id, "error": "нет в коллективе"})
				continue
			}
			stepPrompt := fmt.Sprintf("[Роль: %s]\n[COL: %s]\n[Задача]: %s", m.Role, brief, context)
			rep, ms := askDeptPolygon(id, stepPrompt)
			steps = append(steps, map[string]any{"id": id, "role": m.Role, "model": m.Model, "reply": rep, "ms": ms})
			orgBus.Emit("hub", "team.step", map[string]any{"id": id, "role": m.Role, "ms": ms, "reply": truncRunes(rep, 200)})
			context = task + "\n[" + m.Role + "]: " + rep
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{
			"ok": true, "task": task, "col": brief, "steps": steps,
			"total_ms": time.Since(t0).Milliseconds(), "avail_ram_mb": getAvailMemMB(),
		})
	})
}
