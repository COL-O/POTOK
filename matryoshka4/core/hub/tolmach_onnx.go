package main

import (
	"bufio"
	"encoding/json"
	"fmt"
	"math"
	"net/http"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"sync"
	"time"
	"unicode"

	ort "github\x2ecom/yalue/onnxruntime_go"
)

type WordPieceVocab struct {
	tok2id map[string]int64
	unkID  int64
	clsID  int64
	sepID  int64
}

func loadWordPieceVocab(path string) (*WordPieceVocab, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer f.Close()
	v := &WordPieceVocab{tok2id: make(map[string]int64, 120000), unkID: 100, clsID: 101, sepID: 102}
	sc := bufio.NewScanner(f)
	var idx int64
	for sc.Scan() {
		tok := strings.TrimRight(sc.Text(), "\r\n")
		v.tok2id[tok] = idx
		switch tok {
		case "[UNK]":
			v.unkID = idx
		case "[CLS]":
			v.clsID = idx
		case "[SEP]":
			v.sepID = idx
		}
		idx++
	}
	return v, sc.Err()
}

func (v *WordPieceVocab) Encode(text string, maxLen int) ([]int64, []int64, []int64) {
	text = strings.ToLower(strings.TrimSpace(text))
	var words []string
	var cur strings.Builder
	for _, r := range text {
		if unicode.IsSpace(r) {
			if cur.Len() > 0 {
				words = append(words, cur.String())
				cur.Reset()
			}
		} else if unicode.IsPunct(r) || unicode.IsSymbol(r) {
			if cur.Len() > 0 {
				words = append(words, cur.String())
				cur.Reset()
			}
			words = append(words, string(r))
		} else {
			cur.WriteRune(r)
		}
	}
	if cur.Len() > 0 {
		words = append(words, cur.String())
	}

	ids := make([]int64, 0, maxLen)
	ids = append(ids, v.clsID)
	for _, w := range words {
		if len(ids) >= maxLen-1 {
			break
		}
		runes := []rune(w)
		start := 0
		bad := false
		var subIDs []int64
		for start < len(runes) {
			end := len(runes)
			matched := int64(-1)
			for end > start {
				sub := string(runes[start:end])
				if start > 0 {
					sub = "##" + sub
				}
				if id, ok := v.tok2id[sub]; ok {
					matched = id
					break
				}
				end--
			}
			if matched < 0 {
				bad = true
				break
			}
			subIDs = append(subIDs, matched)
			start = end
		}
		if bad {
			ids = append(ids, v.unkID)
		} else {
			for _, id := range subIDs {
				if len(ids) >= maxLen-1 {
					break
				}
				ids = append(ids, id)
			}
		}
	}
	ids = append(ids, v.sepID)
	n := len(ids)
	mask := make([]int64, n)
	types := make([]int64, n)
	for i := 0; i < n; i++ {
		mask[i] = 1
	}
	return ids, mask, types
}

type ONNXEncoder struct {
	name     string
	maxLen   int
	hasTypes bool
	vocab    *WordPieceVocab
	session  *ort.DynamicAdvancedSession
	mu       sync.Mutex
}

func newONNXEncoder(name, dir string, maxLen int) (*ONNXEncoder, error) {
	vocab, err := loadWordPieceVocab(filepath.Join(dir, "vocab.txt"))
	if err != nil {
		return nil, err
	}
	mPath := filepath.Join(dir, "model.onnx")
	ins, outs, err := ort.GetInputOutputInfo(mPath)
	if err != nil {
		return nil, err
	}
	var inNames []string
	hasTypes := false
	for _, info := range ins {
		inNames = append(inNames, info.Name)
		if info.Name == "token_type_ids" {
			hasTypes = true
		}
	}
	outName := "last_hidden_state"
	if len(outs) > 0 {
		outName = outs[0].Name
	}
	sess, err := ort.NewDynamicAdvancedSession(mPath, inNames, []string{outName}, nil)
	if err != nil {
		return nil, err
	}
	return &ONNXEncoder{name: name, maxLen: maxLen, hasTypes: hasTypes, vocab: vocab, session: sess}, nil
}

func (e *ONNXEncoder) Embed(text string) ([]float32, int64, error) {
	t0 := time.Now()
	ids, mask, types := e.vocab.Encode(text, e.maxLen)
	seqLen := int64(len(ids))
	shape := ort.NewShape(1, seqLen)

	inIDs, err := ort.NewTensor(shape, ids)
	if err != nil {
		return nil, 0, err
	}
	defer inIDs.Destroy()
	inMask, err := ort.NewTensor(shape, mask)
	if err != nil {
		return nil, 0, err
	}
	defer inMask.Destroy()
	inTypes, err := ort.NewTensor(shape, types)
	if err != nil {
		return nil, 0, err
	}
	defer inTypes.Destroy()

	outData := make([]float32, seqLen*312)
	outTensor, err := ort.NewTensor(ort.NewShape(1, seqLen, 312), outData)
	if err != nil {
		return nil, 0, err
	}
	defer outTensor.Destroy()

	inputs := []ort.Value{inIDs, inMask}
	if e.hasTypes {
		inputs = append(inputs, inTypes)
	}
	e.mu.Lock()
	err = e.session.Run(inputs, []ort.Value{outTensor})
	e.mu.Unlock()
	if err != nil {
		return nil, 0, err
	}

	vec := make([]float32, 312)
	var active float32
	for s := int64(0); s < seqLen; s++ {
		if mask[s] == 1 {
			active++
			off := s * 312
			for d := 0; d < 312; d++ {
				vec[d] += outData[off+int64(d)]
			}
		}
	}
	if active == 0 {
		active = 1
	}
	var norm float64
	for d := 0; d < 312; d++ {
		vec[d] /= active
		norm += float64(vec[d]) * float64(vec[d])
	}
	inv := float32(1.0 / (math.Sqrt(norm) + 1e-12))
	for d := 0; d < 312; d++ {
		vec[d] *= inv
	}
	return vec, time.Since(t0).Milliseconds(), nil
}

func cosineSim312(a, b []float32) float64 {
	var dot float64
	for i := 0; i < 312 && i < len(a) && i < len(b); i++ {
		dot += float64(a[i]) * float64(b[i])
	}
	return dot
}

type TolmachHub struct {
	ready  bool
	errStr string
	frida  *ONNXEncoder
	turbo  *ONNXEncoder
	mu     sync.RWMutex
	cache  map[string][]float32
}

var tolmachGo = &TolmachHub{cache: make(map[string][]float32)}

// Состояние фоновой переиндексации (см. POST /api/tolmach/reindex).
var (
	tolmachReindexMu      sync.Mutex
	tolmachReindexRunning bool
	tolmachReindexLastN   int
	tolmachReindexLastAt  string
)

func initTolmachONNX() {
	base := hubDir()
	ort.SetSharedLibraryPath(filepath.Join(base, "lib", "libonnxruntime.so"))
	if err := ort.InitializeEnvironment(); err != nil {
		tolmachGo.errStr = err.Error()
		return
	}
	f, err1 := newONNXEncoder("rubert-mini-frida", filepath.Join(base, "models/tolmach_go/rubert-mini-frida"), 512)
	t, err2 := newONNXEncoder("rubert-tiny-turbo", filepath.Join(base, "models/tolmach_go/rubert-tiny-turbo"), 2048)
	if err1 != nil || err2 != nil {
		tolmachGo.errStr = fmt.Sprintf("frida:%v | turbo:%v", err1, err2)
		return
	}
	tolmachGo.frida = f
	tolmachGo.turbo = t
	tolmachGo.ready = true
	// Полную переиндексацию при старте не запускаем: 300+ карточек на CPU без AVX2
	// занимают ~6 минут и душат мозг (:18301). Индексируем только пустой индекс,
	// остальное — по требованию через POST /api/tolmach/reindex.
	go func() {
		coreDB.mu.RLock()
		n := len(coreDB.Vectors)
		coreDB.mu.RUnlock()
		if n < 50 {
			coreDB.IndexAllVectors()
			compactSnapshot()
		}
	}()
}

func tolmachSearchObraz(query string, topK int) []map[string]any {
	if !tolmachGo.ready {
		return nil
	}
	qVec, _, err := tolmachGo.frida.Embed("search_query: " + query)
	if err != nil {
		return nil
	}
	type hit struct {
		ID    string
		Title string
		Score float64
		Text  string
	}
	var hits []hit
	coreDB.mu.RLock()
	for id, rec := range coreDB.Spaces["amber/society"]["boot_pack"] {
		title := fmt.Sprintf("%v", rec["title"])
		body := fmt.Sprintf("%v %v %v", rec["title"], rec["news"], rec["content"])
		tolmachGo.mu.RLock()
		dVec, ok := tolmachGo.cache[id]
		tolmachGo.mu.RUnlock()
		if !ok {
			r := []rune(body)
			if len(r) > 450 {
				body = string(r[:450])
			}
			v, _, e := tolmachGo.frida.Embed("search_document: " + body)
			if e == nil {
				dVec = v
				tolmachGo.mu.Lock()
				tolmachGo.cache[id] = dVec
				tolmachGo.mu.Unlock()
			}
		}
		if len(dVec) == 312 {
			hits = append(hits, hit{ID: "boot_pack:" + id, Title: title, Score: cosineSim312(qVec, dVec), Text: body})
		}
	}
	coreDB.mu.RUnlock()
	sort.Slice(hits, func(i, j int) bool { return hits[i].Score > hits[j].Score })
	if len(hits) > topK {
		hits = hits[:topK]
	}
	out := make([]map[string]any, 0, len(hits))
	for _, h := range hits {
		out = append(out, map[string]any{"id": h.ID, "title": h.Title, "score": math.Round(h.Score*10000) / 10000, "text": h.Text})
	}
	return out
}

func registerTolmachONNX(mux *http.ServeMux) {
	go initTolmachONNX()

	// Принудительная переиндексация: IndexAllVectors сам по себе запускается
	// только при старте и при пустом индексе, поэтому новые карточки (например,
	// загруженные знания POTOK) без этого не находятся.
	// Переиндексация идёт в фоне: раньше запрос блокировал HTTP на минуты
	// и пересчитывал все 669 векторов заново. Теперь по умолчанию считаются
	// только недостающие (новые карточки), а force=1 — полный пересчёт.
	mux.HandleFunc("POST /api/tolmach/reindex", func(w http.ResponseWriter, r *http.Request) {
		force := r.URL.Query().Get("force") == "1"
		tolmachReindexMu.Lock()
		if tolmachReindexRunning {
			tolmachReindexMu.Unlock()
			w.Header().Set("Content-Type", "application/json; charset=utf-8")
			_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "running": true, "msg": "переиндексация уже идёт"})
			return
		}
		tolmachReindexRunning = true
		tolmachReindexMu.Unlock()
		go func() {
			var n int
			if force {
				n = coreDB.ReindexAllVectors()
			} else {
				n = coreDB.IndexAllVectors()
			}
			compactSnapshot()
			tolmachReindexMu.Lock()
			tolmachReindexRunning = false
			tolmachReindexLastN = n
			tolmachReindexLastAt = time.Now().Format("15:04:05")
			tolmachReindexMu.Unlock()
		}()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "started": true, "force": force})
	})

	mux.HandleFunc("GET /api/tolmach/reindex/status", func(w http.ResponseWriter, r *http.Request) {
		tolmachReindexMu.Lock()
		running, n, at := tolmachReindexRunning, tolmachReindexLastN, tolmachReindexLastAt
		tolmachReindexMu.Unlock()
		coreDB.mu.RLock()
		total := len(coreDB.Vectors)
		p2 := 0
		for k := range coreDB.Vectors {
			if strings.HasPrefix(k, "polyana_2/") {
				p2++
			}
		}
		coreDB.mu.RUnlock()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "running": running, "last_indexed": n, "last_at": at, "vectors_total": total, "vectors_polyana_2": p2})
	})

	mux.HandleFunc("GET /api/tolmach/status", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{
			"ok":     tolmachGo.ready,
			"engine": "100% Pure Go + libonnxruntime.so.1.32.0",
			"models": []string{"rubert-mini-frida (512 tok, 7L, 312d)", "rubert-tiny-turbo (2048 tok, 3L, 312d)"},
			"error":  tolmachGo.errStr,
		})
	})

	mux.HandleFunc("POST /api/tolmach/embed", func(w http.ResponseWriter, r *http.Request) {
		var in struct {
			Model string `json:"model"`
			Mode  string `json:"mode"`
			Text  string `json:"text"`
		}
		_ = json.NewDecoder(r.Body).Decode(&in)
		if !tolmachGo.ready {
			http.Error(w, "tolmach initializing", 503)
			return
		}
		enc := tolmachGo.frida
		txt := in.Text
		if in.Model == "turbo" || len([]rune(txt)) > 480 {
			enc = tolmachGo.turbo
		} else {
			pref := "search_query: "
			if in.Mode == "document" {
				pref = "search_document: "
			} else if in.Mode == "paraphrase" {
				pref = "paraphrase: "
			}
			txt = pref + txt
		}
		vec, ms, err := enc.Embed(txt)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": err == nil, "model": enc.name, "dim": len(vec), "latency_ms": ms, "vector_head": vec[:8]})
	})

	mux.HandleFunc("POST /api/tolmach/search_obraz", func(w http.ResponseWriter, r *http.Request) {
		var in struct {
			Query string `json:"query"`
			TopK  int    `json:"top_k"`
		}
		_ = json.NewDecoder(r.Body).Decode(&in)
		if in.TopK <= 0 {
			in.TopK = 3
		}
		t0 := time.Now()
		hits := coreDB.SemanticSearch(in.Query, in.TopK)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "engine": "rubert-mini-frida + coreDB", "latency_ms": time.Since(t0).Milliseconds(), "hits": hits})
	})
}

func tolmachIsLoop(a, b string) (bool, float64) {
	if !tolmachGo.ready || a == "" || b == "" { return false, 0 }
	va, _, e1 := tolmachGo.frida.Embed("paraphrase: " + a)
	vb, _, e2 := tolmachGo.frida.Embed("paraphrase: " + b)
	if e1 != nil || e2 != nil { return false, 0 }
	sim := cosineSim312(va, vb)
	return sim > 0.92, sim
}
