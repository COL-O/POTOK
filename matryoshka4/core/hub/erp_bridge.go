package main

// erp_bridge.go — мост между организмом Матрёшки-3 и модульной ERP iota-sdk.
//
// ERP (iota-sdk) живёт отдельным сервером (:3200) на своём PostgreSQL (:5438).
// Организм не поглощает её, а состыковывает:
//
//   * hub следит за здоровьем ERP и публикует в шину erp.health;
//   * ERP может прислать факт (склад, позиции, заказы) — факт ложится в
//     общий поток как erp.fact;
//   * факт склада сразу можно сличить с образом проекта через
//     POST /api/v3/project/compare — ERP становится источником «что есть»,
//     а COL-образ завода — «полным образом».
//
// Так ERP входит в монолитное пространство не копией кода, а участником
// единого потока событий и общих баз.

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/http/cookiejar"
	"net/url"
	"os"
	"strings"
	"sync"
	"time"
)

type ERPState struct {
	URL       string `json:"url"`
	Healthy   bool   `json:"healthy"`
	Status    string `json:"status,omitempty"`
	Version   string `json:"version,omitempty"`
	CheckedAt string `json:"checked_at"`
	LatencyMs int64  `json:"latency_ms"`
	Err       string `json:"err,omitempty"`
	Facts     int    `json:"facts"`
}

var (
	erpMu    sync.RWMutex
	erpState = ERPState{URL: "http://127.0.0.1:3200", Status: "unknown"}
)

func erpBaseURL() string {
	if u := os.Getenv("IOTA_ERP_URL"); u != "" {
		return u
	}
	return "http://127.0.0.1:3200"
}

// probeERP один раз опрашивает /health и обновляет состояние.
func probeERP() ERPState {
	base := erpBaseURL()
	st := ERPState{URL: base, CheckedAt: time.Now().Format("15:04:05")}
	start := time.Now()
	client := &http.Client{Timeout: 3 * time.Second}
	resp, err := client.Get(base + "/health")
	st.LatencyMs = time.Since(start).Milliseconds()
	if err != nil {
		st.Status = "down"
		st.Err = err.Error()
	} else {
		defer resp.Body.Close()
		st.Healthy = resp.StatusCode < 400
		if st.Healthy {
			st.Status = "up"
		} else {
			st.Status = fmt.Sprintf("http %d", resp.StatusCode)
		}
		var body map[string]any
		if json.NewDecoder(resp.Body).Decode(&body) == nil {
			if v, ok := body["version"].(string); ok {
				st.Version = v
			}
			if v, ok := body["status"].(string); ok && v != "" {
				st.Status = v
			}
		}
	}
	erpMu.Lock()
	st.Facts = erpState.Facts
	erpState = st
	erpMu.Unlock()
	return st
}

// ERP-факт: то, что реально есть (склад, позиции, заказы).
type ERPFact struct {
	Kind   string         `json:"kind"` // warehouse | positions | orders | custom
	Target string         `json:"target,omitempty"`
	Items  []ERPFactItem  `json:"items"`
	Meta   map[string]any `json:"meta,omitempty"`
}

type ERPFactItem struct {
	ID    string  `json:"id"`
	Title string  `json:"title"`
	Qty   float64 `json:"qty"`
	Unit  string  `json:"unit,omitempty"`
}

func factToProjectNode(f ERPFact) ProjectNode {
	n := ProjectNode{ID: f.Target, Title: f.Kind}
	if n.ID == "" {
		n.ID = f.Kind
	}
	for _, it := range f.Items {
		n.Children = append(n.Children, ProjectNode{ID: it.ID, Title: it.Title, Qty: it.Qty})
	}
	return n
}

func registerERPBridge(mux *http.ServeMux) {
	mux.HandleFunc("GET /api/v3/erp/status", func(w http.ResponseWriter, r *http.Request) {
		st := probeERP()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(st)
	})

	// Факт от ERP (или от любого адаптера) — входит в общий поток.
	mux.HandleFunc("POST /api/v3/erp/fact", func(w http.ResponseWriter, r *http.Request) {
		var f ERPFact
		if err := json.NewDecoder(r.Body).Decode(&f); err != nil || f.Kind == "" {
			http.Error(w, "нужен kind и items[]", 400)
			return
		}
		erpMu.Lock()
		erpState.Facts++
		facts := erpState.Facts
		erpMu.Unlock()
		ev := orgBus.Emit("iota-erp", "erp.fact", map[string]any{
			"kind": f.Kind, "target": f.Target, "items": f.Items, "meta": f.Meta,
		})
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "event_id": ev.ID, "facts": facts})
	})

	// Сличить факт ERP с образом проекта прямо на лету.
	mux.HandleFunc("POST /api/v3/erp/compare", func(w http.ResponseWriter, r *http.Request) {
		var in struct {
			Target ProjectNode `json:"target"`
			Fact   ERPFact     `json:"fact"`
		}
		if err := json.NewDecoder(r.Body).Decode(&in); err != nil || nodeKey(in.Target) == "" || in.Fact.Kind == "" {
			http.Error(w, "нужен target (образ) и fact (что есть)", 400)
			return
		}
		res := compareTrees(in.Target, factToProjectNode(in.Fact))
		saveCompareToCozo(res, in.Target, factToProjectNode(in.Fact))
		compareMu.Lock()
		lastCompare = &res
		compareMu.Unlock()
		if res.URA {
			orgBus.Emit("iota-erp", "ura.achieved", map[string]any{
				"project": in.Target.Title, "percent": res.Percent, "source": "erp",
			})
		} else {
			orgBus.Emit("iota-erp", "project.gap", map[string]any{
				"project": in.Target.Title, "percent": res.Percent,
				"missing": res.Missing, "mismatch": res.Mismatch, "extra": res.Extra,
				"source": "erp", "ghosts": res.Gaps,
			})
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(res)
	})
}

// announceERP прописывает ERP в составе сети организма (bases.hello).
func announceERP() {
	orgBus.Emit("hub", "bases.hello", map[string]any{
		"dept": "iota-erp", "title": "IOTA ERP — склад, CRM, финансы",
		"http_port": 3200, "llm_port": 0, "model": "iota-sdk",
		"bases": map[string]any{
			"postgres": map[string]any{"host": "127.0.0.1", "port": 5438, "db": "iota_erp"},
			"graphql":  map[string]any{"path": "/query", "port": 3200},
		},
	})
}

// startERPWatcher держит ERP в поле зрения организма: раз в 30 с проверяет
// здоровье и при смене состояния объявляет об этом в шину.
func startERPWatcher() {
	go func() {
		last := ""
		tick := func() {
			st := probeERP()
			if st.Status != last {
				topic := "erp.down"
				if st.Healthy {
					topic = "erp.up"
					announceERP()
				}
				orgBus.Emit("hub", topic, map[string]any{
					"url": st.URL, "status": st.Status, "latency_ms": st.LatencyMs,
					"version": st.Version,
				})
				last = st.Status
			}
		}
		tick()
		t := time.NewTicker(30 * time.Second)
		defer t.Stop()
		for range t.C {
			tick()
		}
	}()
}

// ─── Забор факта из ERP через GraphQL ───────────────────────────────────────
//
// ERP требует сессию. Мост логинится сам (Email/Password из окружения) и
// хранит cookie в jar. Раз в 5 минут (и по запросу) он забирает склад —
// позиции и продукты — и превращает их в факт «что есть» для Cozo-сличения.

var (
	erpJar     http.CookieJar
	erpJarOnce sync.Once
)

func erpCredentials() (string, string) {
	email := os.Getenv("IOTA_ERP_EMAIL")
	if email == "" {
		email = "test@gmail.com"
	}
	pass := os.Getenv("IOTA_ERP_PASSWORD")
	if pass == "" {
		pass = "TestPass123!"
	}
	return email, pass
}

func erpClient() *http.Client {
	erpJarOnce.Do(func() {
		erpJar, _ = cookiejar.New(nil)
	})
	return &http.Client{Timeout: 20 * time.Second, Jar: erpJar}
}

// erpLogin получает сессию ERP (поля формы — Email и Password).
func erpLogin(c *http.Client) error {
	email, pass := erpCredentials()
	form := url.Values{}
	form.Set("Email", email)
	form.Set("Password", pass)
	req, err := http.NewRequest(http.MethodPost, erpBaseURL()+"/login", strings.NewReader(form.Encode()))
	if err != nil {
		return err
	}
	req.Header.Set("Content-Type", "application/x-www-form-urlencoded")
	resp, err := c.Do(req)
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	_, _ = io.Copy(io.Discard, resp.Body)
	if resp.StatusCode >= 400 {
		return fmt.Errorf("логин ERP: http %d", resp.StatusCode)
	}
	return nil
}

// erpGQL выполняет GraphQL-запрос к ERP (эндпоинт /query).
func erpGQL(c *http.Client, query string) (map[string]any, error) {
	body, _ := json.Marshal(map[string]any{"query": query})
	resp, err := c.Post(erpBaseURL()+"/query", "application/json", bytes.NewReader(body))
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	var out struct {
		Data   map[string]any `json:"data"`
		Errors []any          `json:"errors"`
	}
	if err := json.NewDecoder(resp.Body).Decode(&out); err != nil {
		return nil, err
	}
	if len(out.Errors) > 0 {
		return out.Data, fmt.Errorf("graphql: %v", out.Errors[0])
	}
	return out.Data, nil
}

// pullERPFacts забирает склад ERP и отдаёт его как факт реальности.
// Берём номенклатуру позиций: GraphQL-поле products в текущей сборке iota-sdk
// падает (Count(ctx, nil) — nil dereference), поэтому количество берём из
// позиций (qty=1), а расширение до продуктов оставлено на будущее.
func pullERPFacts() (ERPFact, error) {
	c := erpClient()
	if err := erpLogin(c); err != nil {
		return ERPFact{}, err
	}
	data, err := erpGQL(c, `{ warehousePositions(offset:0,limit:500){ total data { id title barcode } } }`)
	if err != nil {
		return ERPFact{}, err
	}
	fact := ERPFact{Kind: "warehouse", Target: "склад"}
	if wp, ok := data["warehousePositions"].(map[string]any); ok {
		if arr, ok := wp["data"].([]any); ok {
			for _, it := range arr {
				m, _ := it.(map[string]any)
				if m == nil {
					continue
				}
				fact.Items = append(fact.Items, ERPFactItem{
					ID: fmt.Sprintf("%v", m["id"]), Title: fmt.Sprintf("%v", m["title"]),
					Qty: 1, Unit: "шт",
				})
			}
		}
	}
	return fact, nil
}

// registerERPPull подключает забор факта по запросу и по расписанию.
func registerERPPull(mux *http.ServeMux) {
	mux.HandleFunc("POST /api/v3/erp/pull", func(w http.ResponseWriter, r *http.Request) {
		fact, err := pullERPFacts()
		if err != nil {
			w.Header().Set("Content-Type", "application/json; charset=utf-8")
			w.WriteHeader(502)
			_ = json.NewEncoder(w).Encode(map[string]any{"ok": false, "error": err.Error()})
			return
		}
		erpMu.Lock()
		erpState.Facts++
		n := erpState.Facts
		erpMu.Unlock()
		ev := orgBus.Emit("iota-erp", "erp.fact", map[string]any{
			"kind": fact.Kind, "target": fact.Target, "items": fact.Items,
			"source": "graphql-pull", "facts": n,
		})
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{
			"ok": true, "event_id": ev.ID, "items": len(fact.Items), "fact_number": n,
		})
	})

	go func() {
		t := time.NewTicker(5 * time.Minute)
		defer t.Stop()
		for range t.C {
			if _, err := pullERPFacts(); err == nil {
				erpMu.Lock()
				erpState.Facts++
				erpMu.Unlock()
			}
		}
	}()
}
