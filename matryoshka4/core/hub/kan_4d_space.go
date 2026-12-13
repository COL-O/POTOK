package main

import (
	"encoding/json"
	"fmt"
	"hash/fnv"
	"math"
	"net/http"
	"os"
	"strings"
	"sync"
	"time"
)

type Coord4D struct {
	X       float64 `json:"x"`
	Y       float64 `json:"y"`
	Z       float64 `json:"z"`
	T       int64   `json:"t_us"`
	R       float64 `json:"radius"`
	Zone    string  `json:"zone"`
	Source  string  `json:"source"`
	KanNode int     `json:"kan_node"`
}
type Vector4DCfg struct {
	SphereRadius      float64 `json:"sphere_radius"`
	CoreZoneRadius    float64 `json:"core_zone_radius"`
	VectorDimKan      int     `json:"vector_dim_kan"`
	VectorDimTolmach  int     `json:"vector_dim_tolmach"`
	UseSemantic312D   bool    `json:"use_semantic_312d"`
	SpreadActivation  bool    `json:"spread_activation"`
	Pass4DToLLM       bool    `json:"pass_4d_to_llm"`
	AutoBindSymbiosis bool    `json:"auto_bind_symbiosis"`
}

func loadVector4DCfg() Vector4DCfg {
	c := Vector4DCfg{SphereRadius: 1000.0, CoreZoneRadius: 450.0, VectorDimKan: 16, VectorDimTolmach: 312, UseSemantic312D: true, SpreadActivation: true, Pass4DToLLM: false, AutoBindSymbiosis: true}
	if b, err := os.ReadFile(hubPath("configs", "vector_4d_space.json")); err == nil {
		_ = json.Unmarshal(b, &c)
	}
	if c.SphereRadius <= 0 {
		c.SphereRadius = 1000.0
	}
	if c.CoreZoneRadius <= 0 {
		c.CoreZoneRadius = 450.0
	}
	return c
}
// coordCache — запомненные 4D-координаты: ONNX-энкодер один, и очередь
// к нему не должна подвешивать витрины. Повторный текст берётся из кэша.
var (
	coordCacheMu sync.RWMutex
	coordCache   = make(map[string]Coord4D, 4096)
	coordCacheLimit = 16384
	coordCacheOnce sync.Once
	coordCacheDirty int
)

// coordCacheFile — дисковый кэш 4D-координат. Первый прогрев мира на CPU без AVX2
// считает эмбеддинги минутами; кэш позволяет перезапуску хаба не ждать заново.
func coordCacheFile() string {
	if root := os.Getenv("M4_ROOT"); root != "" {
		return root + "/data/vector4d_cache.json"
	}
	return hubPath("data", "vector4d_cache.json")
}

func initCoordCache() {
	coordCacheOnce.Do(func() {
		b, err := os.ReadFile(coordCacheFile())
		if err != nil {
			return
		}
		var m map[string]Coord4D
		if json.Unmarshal(b, &m) != nil {
			return
		}
		coordCacheMu.Lock()
		for k, v := range m {
			coordCache[k] = v
		}
		coordCacheMu.Unlock()
	})
}

func saveCoordCache() {
	coordCacheMu.RLock()
	m := make(map[string]Coord4D, len(coordCache))
	for k, v := range coordCache {
		m[k] = v
	}
	coordCacheMu.RUnlock()
	b, err := json.Marshal(m)
	if err != nil {
		return
	}
	path := coordCacheFile()
	_ = os.MkdirAll(strings.TrimSuffix(path, "/vector4d_cache.json"), 0o755)
	tmp := path + ".tmp"
	if os.WriteFile(tmp, b, 0o644) == nil {
		_ = os.Rename(tmp, path)
	}
}

func compute4DCoord(seed string) Coord4D {
	if c, ok := coordCacheGet(seed); ok {
		return c
	}
	c := compute4DCoordUncached(seed)
	coordCachePut(seed, c)
	return c
}

func coordCacheGet(seed string) (Coord4D, bool) {
	coordCacheMu.RLock()
	c, ok := coordCache[seed]
	coordCacheMu.RUnlock()
	return c, ok
}

func coordCachePut(seed string, c Coord4D) {
	coordCacheMu.Lock()
	if len(coordCache) >= coordCacheLimit {
		coordCache = make(map[string]Coord4D, coordCacheLimit)
	}
	_, existed := coordCache[seed]
	coordCache[seed] = c
	dirty := 0
	if !existed {
		coordCacheDirty++
		dirty = coordCacheDirty
	}
	coordCacheMu.Unlock()
	if !existed && dirty%40 == 0 {
		go saveCoordCache()
	}
}

func compute4DCoordUncached(seed string) Coord4D {
	cfg := loadVector4DCfg()
	var x, y, z float64
	src := "hash_64"
	kNode := 0
	if cfg.UseSemantic312D && tolmachGo.ready && tolmachGo.frida != nil && strings.TrimSpace(seed) != "" {
		if vec, _, err := tolmachGo.frida.Embed("search_query: " + seed); err == nil && len(vec) >= 312 {
			var sx, sy, sz float64
			for i := 0; i < 104; i++ {
				sx += float64(vec[i])
				sy += float64(vec[i+104])
				sz += float64(vec[i+208])
			}
			x = math.Tanh(sx*0.45) * cfg.SphereRadius
			y = math.Tanh(sy*0.45) * cfg.SphereRadius
			z = math.Tanh(sz*0.45) * cfg.SphereRadius
			src = "312d_frida"
			kNode = int(math.Abs(sx*10000+sy*1000+sz*100)) % KanNodes
		}
	}
	if src == "hash_64" {
		h := fnv.New64a()
		_, _ = h.Write([]byte(seed))
		s := h.Sum64()
		x = (float64(int64(s&0xffff)-32768) / 32768.0) * cfg.SphereRadius
		y = (float64(int64((s>>16)&0xffff)-32768) / 32768.0) * cfg.SphereRadius
		z = (float64(int64((s>>32)&0xffff)-32768) / 32768.0) * cfg.SphereRadius
		kNode = int(s % uint64(KanNodes))
	}
	r := math.Sqrt(x*x + y*y + z*z)
	zone := "периферия"
	if r <= cfg.CoreZoneRadius {
		zone = "ядро"
	} else if r <= cfg.SphereRadius*0.85 {
		zone = "орбита"
	}
	return Coord4D{X: math.Round(x*100) / 100, Y: math.Round(y*100) / 100, Z: math.Round(z*100) / 100, T: time.Now().UnixMicro(), R: math.Round(r*100) / 100, Zone: zone, Source: src, KanNode: kNode}
}
func buildKan4DContext(speaker, prompt string) (Coord4D, string) {
	cfg := loadVector4DCfg()
	c := compute4DCoord(prompt)
	kanSpace.mu.RLock()
	cols := append([]KanColony(nil), kanSpace.colonies...)
	kanSpace.mu.RUnlock()
	colName := "нет"
	if len(cols) > 0 {
		idx := c.KanNode % len(cols)
		colName = cols[idx].Object
		kanSpace.mu.Lock(); if idx < len(kanSpace.colonies) { kanSpace.colonies[idx].Population++ }; kanSpace.mu.Unlock()
		if cfg.AutoBindSymbiosis && strings.TrimSpace(prompt) != "" {
			id := fmt.Sprintf("auto_%d", idx)
			dbUpsertNS("amber/society", "symbiosis", id, map[string]any{"id": "symbiosis:" + id, "object": colName, "colony": cols[idx].ID, "tolmach": "rubert-mini-frida", "role": speaker, "kind": "312D-4D-связь", "title": "Симбиоз 4D: " + colName, "ts": time.Now().Unix()})
		}
	}
	spreadCnt := 0
	if cfg.SpreadActivation && tolmachGo.ready && strings.TrimSpace(prompt) != "" {
		spreadCnt = len(coreDB.SpreadActivation(prompt, false))
	}
	return c, fmt.Sprintf("[4D (%s): (%.0f, %.0f, %.0f) R=%.0f (%s) | KAN #%d (%s) | граф-волна: %d]", c.Source, c.X, c.Y, c.Z, c.R, c.Zone, c.KanNode, colName, spreadCnt)
}
func registerKAN4DSpace(mux *http.ServeMux) {
	initCoordCache()
	mux.HandleFunc("GET /api/kan/4d_sphere", func(w http.ResponseWriter, r *http.Request) {
		q := r.URL.Query().Get("q")
		if q == "" {
			q = "center_origin"
		}
		c := compute4DCoord(q)
		recordObserve("kan", "INFO", fmt.Sprintf("4D-сфера [%s/%s] -> (X:%.1f, Y:%.1f, Z:%.1f, R:%.1f, %s, KAN#%d)", q, c.Source, c.X, c.Y, c.Z, c.R, c.Zone, c.KanNode), 0)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "model": "Semantic 312D -> OpenSCAD 4D", "origin": []float64{0, 0, 0}, "kan_nodes": KanNodes, "coord": c})
	})
}
