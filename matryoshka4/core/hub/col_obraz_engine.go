package main

import (
	"encoding/json"
	"fmt"
	"math"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strings"
	"sync"
	"time"
)

type ColObraz struct {
	ID          string   `json:"id"`
	ParentID    string   `json:"parent_id"`
	Tier        int      `json:"tier"`
	Kind        string   `json:"kind"`
	Title       string   `json:"title"`
	Explain     string   `json:"explain"`
	X           float64  `json:"x"`
	Y           float64  `json:"y"`
	Z           float64  `json:"z"`
	W           float64  `json:"w"`
	KanNode     int      `json:"kan_node"`
	Zone        string   `json:"zone"`
	URA         bool     `json:"ura"`
	SchemaSteps []string `json:"schema_steps"`
	Variants    []string `json:"variants,omitempty"`
	UpdatedAt   string   `json:"updated_at"`
}

type ColEdge struct {
	Src    string `json:"src"`
	Dst    string `json:"dst"`
	Branch string `json:"branch"`
}

type ColEngine struct {
	mu    sync.RWMutex
	nodes map[string]*ColObraz
	order []string
	edges []ColEdge
}

var colEngine = &ColEngine{nodes: map[string]*ColObraz{}}

func (e *ColEngine) AddNode(kind, title, explain, parentID string, tier int) *ColObraz {
	e.mu.Lock()
	defer e.mu.Unlock()
	id := fmt.Sprintf("col_%d", time.Now().UnixNano()%10000000)
	if tier < 1 {
		tier = 1
	}
	c4 := compute4DCoord(title + " " + explain)
	idx := len(e.order)
	ang := float64(idx) * 2.399963229728653
	rad := 0.28 + float64(idx%5)*0.11
	yVal := -0.68 + float64(tier-1)*0.32
	wVal := math.Max(-0.95, math.Min(1.2, -0.8+float64(tier-1)*0.42))
	n := &ColObraz{
		ID: id, ParentID: parentID, Tier: tier, Kind: kind, Title: title, Explain: explain,
		X: math.Round(math.Cos(ang)*rad*1000) / 1000, Y: math.Round(yVal*1000) / 1000,
		Z: math.Round(math.Sin(ang)*rad*1000) / 1000, W: math.Round(wVal*1000) / 1000,
		KanNode: c4.KanNode, Zone: c4.Zone, URA: isNodeUra4D(id), UpdatedAt: time.Now().Format("15:04:05"),
	}
	e.nodes[id] = n
	e.order = append(e.order, id)
	if parentID != "" {
		br := "shampur"
		if kind == "question" {
			br = "risk_right"
		}
		e.edges = append(e.edges, ColEdge{Src: parentID, Dst: id, Branch: br})
	}
	return n
}

func (e *ColEngine) AutoLayoutCanon4D() {
	e.mu.Lock()
	defer e.mu.Unlock()
	golden := 2.399963229728653
	for i, id := range e.order {
		n := e.nodes[id]
		if n == nil {
			continue
		}
		ang := float64(i) * golden
		rad := 0.18 + float64(n.Tier-1)*0.16
		if n.Kind == "star" || n.Kind == "conglomerate" {
			rad = 0.0
		}
		n.X = math.Round(math.Cos(ang)*rad*1000) / 1000
		n.Z = math.Round(math.Sin(ang)*rad*1000) / 1000
		n.Y = math.Round((-0.70+float64(n.Tier-1)*0.32)*1000) / 1000
		n.W = math.Round(math.Max(-0.95, math.Min(1.20, -0.80+float64(n.Tier-1)*0.40))*1000) / 1000
	}
}
func (e *ColEngine) BuildProjectBlueprint() {
	e.mu.Lock()
	e.nodes = map[string]*ColObraz{}
	e.order = nil
	e.edges = nil
	e.mu.Unlock()
	nCell1 := e.AddNode("cell", "Базы Знаний: amber + polyana_2", "Хранилище фактов, уставов и паспортов деталей", "", 1)
	nCell2 := e.AddNode("cell", "Граф 4D: CozoDB + HNSW", "Векторные слоты, временные срезы и проверка УРА/Плавление", "", 1)
	nDesk1 := e.AddNode("desk", "Стол Толмача: 312D Frida + 40K GoKAN", "Переводит слова и карточки в резонансные 4D-координаты", nCell1.ID, 2)
	nDesk2 := e.AddNode("desk", "Стол Конструктора: OpenSCAD + SDFX", "Генерирует параметрические 3D-детали (.stl) из схем", nCell2.ID, 2)
	nDept1 := e.AddNode("dept", "Отдел Мышления: LFM2.5 + Штаб", "Синтез решений, проверка смыслов и план задач", nDesk1.ID, 3)
	nDept2 := e.AddNode("dept", "Отдел Эфира: NATS :4222 + Yggdrasil", "Мгновенный обмен импульсами датчиков и образами COL", nDesk2.ID, 3)
	nQ := e.AddNode("question", "Вопрос: Допуски и RAM в норме?", "Проверка УРА в CozoDB и свободной памяти > 120 МБ", nDept1.ID, 3)
	_ = e.AddNode("action", "Отвод вправо: Санитар RAM / Плавление", "Правая ветвь ДРАКОН при перегреве или нехватке памяти", nQ.ID, 3)
	nShop1 := e.AddNode("shop", "Цех 1: Ядро Монолита Go (:8200)", "Единый сервер без внешних зависимостей", nDept1.ID, 4)
	nShop2 := e.AddNode("shop", "Цех 2: Производство Поляна-М1", "Трактор, BOM-состав, 3D-модели и телеметрия TinyGo", nDept2.ID, 4)
	nStar := e.AddNode("star", "ЗВЕЗДА: Единый Организм Матрёшка v2", "Вершина сборки проекта — вся система в одном 4D-кристалле", nShop1.ID, 5)
	e.mu.Lock()
	e.edges = append(e.edges, ColEdge{Src: nShop2.ID, Dst: nStar.ID, Branch: "shampur"})
	e.edges = append(e.edges, ColEdge{Src: nQ.ID, Dst: nShop1.ID, Branch: "shampur"})
	e.mu.Unlock()
	_ = e.AddNode("conglomerate", "НАД-ЗВЕЗДА: Сеть Узлов COL (Со-Ло)", "Рост выше звезды: объединение проектов через Yggdrasil", nStar.ID, 6)
	e.AutoLayoutCanon4D()
}

func (e *ColEngine) ExportOpenSCAD() (string, string) {
	type pt3 struct{ x, y, z float64 }
	e.mu.RLock()
	lines := []string{"// Автогенерация COL (Со-Ло 4D) -> OpenSCAD", "$fn=28; color(\"SaddleBrown\") cylinder(h=130, r1=6, r2=2.5, center=true);"}
	pos := map[string]pt3{}
	for _, id := range e.order {
		n := e.nodes[id]
		if n == nil {
			continue
		}
		x, y, z := n.X*70, n.Z*70, n.Y*85
		pos[id] = pt3{x, y, z}
		col := "Emerald"
		if n.Kind == "star" || n.Kind == "conglomerate" {
			col = "Gold"
		} else if n.Kind == "question" {
			col = "Orange"
		}
		lines = append(lines, fmt.Sprintf("translate([%.2f,%.2f,%.2f]) color(\"%s\") sphere(r=%.1f);", x, y, z, col, 3.2+float64(n.Tier)*0.7))
	}
	for _, ed := range e.edges {
		a, ok1 := pos[ed.Src]
		b, ok2 := pos[ed.Dst]
		if ok1 && ok2 {
			lines = append(lines, fmt.Sprintf("hull(){ translate([%.2f,%.2f,%.2f]) sphere(1.2); translate([%.2f,%.2f,%.2f]) sphere(1.2); }", a.x, a.y, a.z, b.x, b.y, b.z))
		}
	}
	e.mu.RUnlock()
	outDir := filepath.Join(baseMonolithDir(), "workshops", "openscad_4d")
	_ = os.MkdirAll(outDir, 0755)
	scadPath := filepath.Join(outDir, "col_tree_4d.scad")
	stlPath := filepath.Join(outDir, "col_tree_4d.stl")
	_ = os.WriteFile(scadPath, []byte(strings.Join(lines, "\n")), 0644)
	bin := filepath.Join(baseMonolithDir(), "bin", "openscad")
	if _, err := os.Stat(bin); err == nil {
		_ = exec.Command(bin, "-o", stlPath, scadPath).Run()
	}
	return scadPath, stlPath
}

func (e *ColEngine) SaveToCozo() {
	if !cozo4D.ready {
		return
	}
	e.mu.RLock()
	var ns []ColObraz
	for _, id := range e.order {
		if n := e.nodes[id]; n != nil {
			ns = append(ns, *n)
		}
	}
	eds := append([]ColEdge{}, e.edges...)
	e.mu.RUnlock()
	b, err := json.Marshal(map[string]any{"nodes": ns, "edges": eds})
	if err != nil {
		return
	}
	cozo4D.mu.Lock()
	prev := cozo4D.LastErr
	_, _ = cozo4D.runQ(":create col_blueprint { id: String => payload: String, updated_at: String }", nil)
	_, _ = cozo4D.runQ("?[id, payload, updated_at] <- [['active', $p, $t]]\n:put col_blueprint { id => payload, updated_at }", map[string]any{"p": string(b), "t": time.Now().Format(time.RFC3339)})
	cozo4D.LastErr = prev
	cozo4D.mu.Unlock()
}

func (e *ColEngine) LoadFromCozo() bool {
	if !cozo4D.ready {
		return false
	}
	cozo4D.mu.Lock()
	res, err := cozo4D.runQ("?[payload] := *col_blueprint{id: 'active', payload}", nil)
	cozo4D.mu.Unlock()
	if err != nil || len(res.Rows) == 0 {
		return false
	}
	raw := rowStr(res.Rows[0], 0)
	return e.ImportJSON([]byte(raw)) > 0
}

func (e *ColEngine) ImportJSON(raw []byte) int {
	var in struct {
		Nodes []ColObraz `json:"nodes"`
		Edges []ColEdge  `json:"edges"`
	}
	if err := json.Unmarshal(raw, &in); err != nil || len(in.Nodes) == 0 {
		return 0
	}
	e.mu.Lock()
	e.nodes = map[string]*ColObraz{}
	e.order = nil
	e.edges = nil
	for i := range in.Nodes {
		n := in.Nodes[i]
		if n.ID == "" {
			n.ID = fmt.Sprintf("imp_%d_%d", time.Now().UnixNano()%100000, i)
		}
		if n.Tier < 1 {
			n.Tier = 1
		}
		if n.Kind == "" {
			n.Kind = "action"
		}
		c4 := compute4DCoord(n.Title + " " + n.Explain)
		n.KanNode = c4.KanNode
		n.Zone = c4.Zone
		n.URA = isNodeUra4D(n.ID)
		cp := n
		e.nodes[cp.ID] = &cp
		e.order = append(e.order, cp.ID)
	}
	e.edges = append(e.edges, in.Edges...)
	e.mu.Unlock()
	e.AutoLayoutCanon4D()
	e.SaveToCozo()
	return len(in.Nodes)
}

func firstChoiceText(choices []struct {
	Message struct {
		Content string `json:"content"`
	} `json:"message"`
}) string {
	for _, c := range choices {
		if strings.TrimSpace(c.Message.Content) != "" {
			return c.Message.Content
		}
	}
	return ""
}

func strAtCol(s []string, i int) string {
	if i >= 0 && i < len(s) {
		return s[i]
	}
	return ""
}


func (e *ColEngine) AddNodeWithSteps(kind, title, explain, parentID string, tier int, steps []string) *ColObraz {
	n := e.AddNode(kind, title, explain, parentID, tier)
	n.SchemaSteps = steps
	return n
}

func (e *ColEngine) BuildSemanticFallback(prompt string) int {
	p := strings.TrimSpace(prompt)
	if p == "" {
		p = "Матрёшка v2: Полная архитектура проекта"
	}
	if isProductionPrompt(p) {
		return e.BuildProductionFallback(p)
	}
	hits := tolmachSearchObraz(p, 6)
	var dbTitles []string
	for _, h := range hits {
		if ttl := strField(h, "title"); ttl != "" {
			dbTitles = append(dbTitles, ttl)
		}
	}
	defaults := []string{
		"База знаний amber/society (Устав и правила)",
		"Производственная база polyana_2/base (Трактор и САПР)",
		"Векторный граф CozoDB + HNSW (Слоты УРА)",
		"Атлас смыслов 40K GoKAN + 312D Frida",
	}
	for len(dbTitles) < 4 {
		dbTitles = append(dbTitles, strAtCol(defaults, len(dbTitles)%4))
	}

	e.mu.Lock()
	e.nodes = map[string]*ColObraz{}
	e.order = nil
	e.edges = nil
	e.mu.Unlock()

	c1 := e.AddNodeWithSteps("cell", "БД 1: "+strAtCol(dbTitles, 0), "Источник правил и смыслов из amber/society", "", 1,
		[]string{"Открыть пространство amber/society", "Выбрать актуальные карточки", "Передать на стол Толмача"})
	c2 := e.AddNodeWithSteps("cell", "БД 2: "+strAtCol(dbTitles, 1), "Производственные паспорта и чертежи polyana_2/base", "", 1,
		[]string{"Чтение BOM-состава трактора", "Сверка допусков деталей", "Передача в САПР-цех"})
	c3 := e.AddNodeWithSteps("cell", "БД 3: "+strAtCol(dbTitles, 2), "4D-граф CozoDB с проверкой плоскости правильных форм (УРА)", "", 1,
		[]string{"Запрос HNSW-соседей", "Проверка статуса УРА / Плавление", "Передача координат"})
	c4 := e.AddNodeWithSteps("cell", "БД 4: "+strAtCol(dbTitles, 3), "Резонансные колонии 40K GoKAN и эмбеддинги 312D", "", 1,
		[]string{"Вычисление 312D-вектора", "Определение колонии GoKAN", "Связывание с 4D-полем"})

	d1 := e.AddNodeWithSteps("desk", "Стол 1: Смысловой Толмач (312D Frida)", "Превращение текста и карточек в 4D-координаты", c1.ID, 2,
		[]string{"Токенизация запроса", "ONNX-инференс 312D", "Запись в векторный слот"})
	d2 := e.AddNodeWithSteps("desk", "Стол 2: Параметрический САПР (OpenSCAD + SDFX)", "Генерация 3D-деталей (.stl) из ДРАКОН-описаний", c2.ID, 2,
		[]string{"Чтение параметров детали", "Генерация .scad / SDFX", "Сборка .stl и проверка геометрии"})
	d3 := e.AddNodeWithSteps("desk", "Стол 3: Контроль 4D-Состояний (CozoDB)", "Мониторинг гармонии узлов и временных срезов", c3.ID, 2,
		[]string{"Сбор метрик узлов", "Сравнение с эталоном", "Формирование отчёта УРА"})
	d4 := e.AddNodeWithSteps("desk", "Стол 4: Аналитик Мышления (LFM2.5 Карусель)", "Синтез решений, планов и 4D-схем по задачам", c4.ID, 2,
		[]string{"Подготовка контекста", "Запрос к LFM2.5 (:18301)", "Валидация структуры ответа"})

	dep1 := e.AddNodeWithSteps("dept", "Отдел 1: Память и Знания Организма", "Единое семантическое ядро без дублей", d1.ID, 3,
		[]string{"Объединение фактов БД 1 и БД 3", "Индексация в 4D-поле"})
	dep2 := e.AddNodeWithSteps("dept", "Отдел 2: Цифровое Производство Поляна-М1", "Сквозной цикл от чертежа до датчиков TinyGo", d2.ID, 3,
		[]string{"Согласование узлов трансмиссии", "Контроль телеметрии"})
	q1 := e.AddNodeWithSteps("question", "Вопрос 1: RAM > 120 МБ и УРА в норме?", "Главный шлюз безопасности монолита", dep1.ID, 3,
		[]string{"Проверка свободной памяти", "Если ДА -> Шампур вверх", "Если НЕТ -> Правый отвод Санитара"})
	_ = e.AddNodeWithSteps("action", "Отвод 1 (Вправо): Санитар RAM и Плавление", "Автоматическая защита при нагрузке", q1.ID, 3,
		[]string{"Сброс тяжёлых кэшей", "Оповещение оператора в Штаб"})
	q2 := e.AddNodeWithSteps("question", "Вопрос 2: Температура КПП <= 80°C?", "Контроль датчиков NATS (:4222)", dep2.ID, 3,
		[]string{"Чтение NATS sensors.temp", "Если ДА -> Продолжить сборку", "Если НЕТ -> Правый отвод защиты"})
	_ = e.AddNodeWithSteps("action", "Отвод 2 (Вправо): Аварийный стоп и охлаждение", "Реакция на перегрев узла", q2.ID, 3,
		[]string{"Блокировка режима", "Запись инцидента в CozoDB"})

	sh1 := e.AddNodeWithSteps("shop", "Цех 1: Ядро Монолита Go (:8200)", "Единый сервер, API, Пульт и 4D-Сфера", q1.ID, 4,
		[]string{"Обслуживание HTTP/WS", "Координация всех цехов"})
	sh2 := e.AddNodeWithSteps("shop", "Цех 2: Сборка и Испытания Поляна-М1", "Материальное воплощение и стенды", q2.ID, 4,
		[]string{"Сборка агрегатов", "Финальный контроль ОТК"})
	sh3 := e.AddNodeWithSteps("shop", "Цех 3: Эфир Связи (NATS + Yggdrasil + DNS)", "Распределённый обмен образами COL", d3.ID, 4,
		[]string{"Маршрутизация IPv6 Yggdrasil", "Трансляция топика col.obraz"})

	star := e.AddNodeWithSteps("star", "ЗВЕЗДА: "+p, "Вершина 4D-Дерева — целостный живой организм", sh1.ID, 5,
		[]string{"Синтез всех 3 цехов", "Полная симультанизация системы"})
	_ = e.AddNodeWithSteps("conglomerate", "НАД-ЗВЕЗДА: Сеть Узлов COL (Со-Ло 4D)", "Рост выше звезды: объединение проектов и знаний", star.ID, 6,
		[]string{"Обмен цельными 4D-образами", "Масштабирование на новые проекты"})

	e.mu.Lock()
	e.edges = append(e.edges,
		ColEdge{Src: d3.ID, Dst: dep1.ID, Branch: "shampur"},
		ColEdge{Src: d4.ID, Dst: dep1.ID, Branch: "shampur"},
		ColEdge{Src: sh2.ID, Dst: star.ID, Branch: "shampur"},
		ColEdge{Src: sh3.ID, Dst: star.ID, Branch: "shampur"},
	)
	e.mu.Unlock()
	e.NormalizeToCanon()
	e.AutoLayoutCanon4D()
	e.SaveToCozo()
	return len(e.order)
}

func extractJSONObject(s string) []byte {
	start := strings.Index(s, "{")
	if start < 0 {
		return nil
	}
	depth := 0
	inStr, esc := false, false
	for i := start; i < len(s); i++ {
		c := s[i]
		if inStr {
			switch {
			case esc:
				esc = false
			case c == '\\':
				esc = true
			case c == '"':
				inStr = false
			}
			continue
		}
		switch c {
		case '"':
			inStr = true
		case '{':
			depth++
		case '}':
			depth--
			if depth == 0 {
				return []byte(s[start : i+1])
			}
		}
	}
	return nil
}

// repairJSON чинит типичные поломки слабых моделей: пропущенную открывающую
// кавычку перед ключом, одинарные кавычки вместо двойных.
func repairJSON(s []byte) []byte {
	out := string(s)
	out = strings.ReplaceAll(out, "'", `"`)
	re := regexp.MustCompile(`([,{]\s*)([A-Za-z_][A-Za-z0-9_]*)\s*"\s*:`)
	out = re.ReplaceAllString(out, `$1"$2":`)
	return []byte(out)
}

// refineScheme уплотняет схему, если слабая модель отдала плоский список:
// разносит узлы по ярусам 1..6 и связывает их последовательной цепочкой,
// чтобы образ читался как маршрут, а не как куча отдельных карточек.
func (e *ColEngine) refineScheme() {
	e.mu.Lock()
	defer e.mu.Unlock()
	n := len(e.order)
	if n < 4 {
		return
	}
	maxT := 0
	for _, id := range e.order {
		if nd := e.nodes[id]; nd != nil && nd.Tier > maxT {
			maxT = nd.Tier
		}
	}
	if maxT <= 1 {
		for i, id := range e.order {
			if nd := e.nodes[id]; nd != nil {
				nd.Tier = 1 + i*5/(n-1)
			}
		}
	}
	if len(e.edges) < n-1 {
		have := map[string]bool{}
		for _, ed := range e.edges {
			have[ed.Src+"->"+ed.Dst] = true
		}
		for i := 0; i+1 < n; i++ {
			src, dst := e.order[i], e.order[i+1]
			if !have[src+"->"+dst] {
				e.edges = append(e.edges, ColEdge{Src: src, Dst: dst, Branch: "shampur"})
			}
		}
	}
}

func (e *ColEngine) BuildFromAIPrompt(prompt string) (int, string, error) {
	low := strings.ToLower(prompt)
	if strings.Contains(low, "полностью") || strings.Contains(low, "подробно") || strings.Contains(low, "весь проект") {
		return e.BuildSemanticFallback(prompt), "fallback", nil
	}
	sys := `Ты архитектор схем ДРАКОН-4D. Верни ТОЛЬКО JSON вида {"nodes":[{"id":"n1","tier":1,"kind":"cell","title":"...","explain":"...","schema_steps":["шаг 1","шаг 2"]}],"edges":[{"src":"n1","dst":"n2","branch":"shampur"}]}. Ярусы tier 1..6. kind: cell|desk|action|question|dept|shop|star|conglomerate. branch: shampur|risk_right. Максимум 8 узлов, без пояснений вне JSON.`
	if txt, err := colAskModel(sys, prompt, 700); err == nil {
		js := extractJSONObject(txt)
		n := 0
		if js != nil {
			n = e.ImportJSON(js)
			if n == 0 {
				n = e.ImportJSON(repairJSON(js))
			}
		}
		orgBus.Emit("hub", "col.ai.reply", map[string]any{"chars": len(txt), "json_ok": js != nil, "nodes": n, "head": truncRunes(txt, 220)})
		if n >= 4 {
			e.refineScheme()
			n = e.NormalizeToCanon()
			e.AutoLayoutCanon4D()
			e.SaveToCozo()
			return n, "model", nil
		}
	} else {
		orgBus.Emit("hub", "col.ai.error", map[string]any{"error": err.Error()})
	}
	return e.BuildSemanticFallback(prompt), "fallback", nil
}

func registerColObrazEngine(mux *http.ServeMux) {
	go func() { time.Sleep(4200 * time.Millisecond); colEngine.LoadFromCozo() }()
	mux.HandleFunc("GET /api/col/field", func(w http.ResponseWriter, r *http.Request) {
		colEngine.mu.RLock()
		var ns []ColObraz
		for _, id := range colEngine.order {
			if n := colEngine.nodes[id]; n != nil {
				ns = append(ns, *n)
			}
		}
		eds := append([]ColEdge{}, colEngine.edges...)
		colEngine.mu.RUnlock()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "nodes": ns, "edges": eds})
	})
	mux.HandleFunc("POST /api/col/preset_project", func(w http.ResponseWriter, r *http.Request) {
		colEngine.BuildProjectBlueprint()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true})
	})
	mux.HandleFunc("POST /api/col/export_scad", func(w http.ResponseWriter, r *http.Request) {
		scad, stl := colEngine.ExportOpenSCAD()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "scad": scad, "stl": stl})
	})
	mux.HandleFunc("POST /api/col/node/add", func(w http.ResponseWriter, r *http.Request) {
		var in struct {
			Kind     string `json:"kind"`
			Title    string `json:"title"`
			Explain  string `json:"explain"`
			ParentID string `json:"parent_id"`
			Tier     int    `json:"tier"`
		}
		_ = json.NewDecoder(r.Body).Decode(&in)
		n := colEngine.AddNode(in.Kind, in.Title, in.Explain, in.ParentID, in.Tier)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "node": n})
	})
	mux.HandleFunc("POST /api/col/edge/add", func(w http.ResponseWriter, r *http.Request) {
		var in ColEdge
		_ = json.NewDecoder(r.Body).Decode(&in)
		colEngine.mu.Lock()
		if in.Src != "" && in.Dst != "" {
			colEngine.edges = append(colEngine.edges, in)
		}
		colEngine.mu.Unlock()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true})
	})
	mux.HandleFunc("POST /api/col/node/step", func(w http.ResponseWriter, r *http.Request) {
		var in struct {
			ID   string `json:"id"`
			Step string `json:"step"`
		}
		_ = json.NewDecoder(r.Body).Decode(&in)
		colEngine.mu.Lock()
		if n := colEngine.nodes[in.ID]; n != nil && strings.TrimSpace(in.Step) != "" {
			n.SchemaSteps = append(n.SchemaSteps, strings.TrimSpace(in.Step))
		}
		colEngine.mu.Unlock()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true})
	})
	mux.HandleFunc("POST /api/col/node/del", func(w http.ResponseWriter, r *http.Request) {
		var in struct {
			ID string `json:"id"`
		}
		_ = json.NewDecoder(r.Body).Decode(&in)
		colEngine.mu.Lock()
		delete(colEngine.nodes, in.ID)
		var ord []string
		for _, x := range colEngine.order {
			if x != in.ID {
				ord = append(ord, x)
			}
		}
		colEngine.order = ord
		colEngine.mu.Unlock()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true})
	})
	mux.HandleFunc("POST /api/col/clear", func(w http.ResponseWriter, r *http.Request) {
		colEngine.mu.Lock()
		colEngine.nodes = map[string]*ColObraz{}
		colEngine.order = nil
		colEngine.edges = nil
		colEngine.mu.Unlock()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true})
	})
	mux.HandleFunc("POST /api/col/layout", func(w http.ResponseWriter, r *http.Request) {
		colEngine.AutoLayoutCanon4D()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true})
	})
	mux.HandleFunc("POST /api/col/run", func(w http.ResponseWriter, r *http.Request) {
		colEngine.mu.RLock()
		var seq []ColObraz
		for _, id := range colEngine.order {
			if n := colEngine.nodes[id]; n != nil {
				seq = append(seq, *n)
			}
		}
		colEngine.mu.RUnlock()
		if b, err := json.Marshal(map[string]any{"event": "col_canon4d_run", "count": len(seq)}); err == nil {
			_ = publishNatsSubject("col.obraz", string(b))
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "sequence": seq})
	})
	mux.HandleFunc("POST /api/col/import", func(w http.ResponseWriter, r *http.Request) {
		var raw json.RawMessage
		_ = json.NewDecoder(r.Body).Decode(&raw)
		cnt := colEngine.ImportJSON(raw)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": cnt > 0, "count": cnt})
	})
	mux.HandleFunc("POST /api/col/ai_build", func(w http.ResponseWriter, r *http.Request) {
		var in struct {
			Prompt string `json:"prompt"`
		}
		_ = json.NewDecoder(r.Body).Decode(&in)
		cnt, src, err := colEngine.BuildFromAIPrompt(in.Prompt)
		if cnt > 0 {
			colEngine.PublishScheme("main_hub", in.Prompt)
		}
		errStr := ""
		if err != nil {
			errStr = err.Error()
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": err == nil && cnt > 0, "count": cnt, "error": errStr, "source": src})
	})
	mux.HandleFunc("POST /api/col/refine", func(w http.ResponseWriter, r *http.Request) {
		colEngine.mu.RLock()
		n := len(colEngine.order)
		colEngine.mu.RUnlock()
		if n >= 4 {
			colEngine.refineScheme()
			colEngine.NormalizeToCanon()
			colEngine.AutoLayoutCanon4D()
			colEngine.SaveToCozo()
			colEngine.PublishScheme("main_hub", "Уплотнённая схема")
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "nodes": n})
	})
	mux.HandleFunc("GET /ui/col.js", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/javascript; charset=utf-8")
		http.ServeFile(w, r, hubPath("configs", "col_ui.js"))
	})
	mux.HandleFunc("GET /ui/col", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		http.ServeFile(w, r, hubPath("configs", "col_ui.html"))
	})
}
