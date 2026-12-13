package main

import (
	"bytes"
	"encoding/base64"
	"encoding/binary"
	"encoding/json"
	"fmt"
	"hash/fnv"
	"io"
	"math"
	"net/http"
	"os"
	"os/signal"
	"sync"
	"sync/atomic"
	"syscall"
	"time"
	"unsafe"
)

const (
	ArenaFile = "/dev/shm/varanasi_v2_arena.mmap"
	KanFile   = "/dev/shm/varanasi_kan_main_hub.mmap"
	Slots     = 256
	SlotSize  = 65536
	KanNodes  = 40000
)

type RingArena struct {
	data   []byte
	cursor uint32
}

func newRingArena() *RingArena {
	tot := Slots * SlotSize
	f, err := os.OpenFile(ArenaFile, os.O_CREATE|os.O_RDWR, 0666)
	if err != nil {
		return nil
	}
	_ = f.Truncate(int64(tot))
	mem, err := syscall.Mmap(int(f.Fd()), 0, tot, syscall.PROT_READ|syscall.PROT_WRITE, syscall.MAP_SHARED)
	if err != nil {
		return nil
	}
	return &RingArena{data: mem}
}

func (a *RingArena) put(msg []byte) int {
	s := int(atomic.AddUint32(&a.cursor, 1) % Slots)
	off := s * SlotSize
	if len(msg) > SlotSize-4 {
		msg = msg[:SlotSize-4]
	}
	binary.LittleEndian.PutUint32(a.data[off:off+4], uint32(len(msg)))
	copy(a.data[off+4:off+4+len(msg)], msg)
	return s
}

func (a *RingArena) get(s int) string {
	off := s * SlotSize
	n := int(binary.LittleEndian.Uint32(a.data[off : off+4]))
	if n <= 0 || n > SlotSize-4 {
		return ""
	}
	return string(a.data[off+4 : off+4+n])
}

func saveStateDB(nodes int, tag string) {
	u := fmt.Sprintf("http://%d.%d.%d.%d:%d/sql", 127, 0, 0, 1, 8097)
	q := fmt.Sprintf("DEFINE NAMESPACE IF NOT EXISTS matryoshka_v2; USE NS matryoshka_v2; DEFINE DATABASE IF NOT EXISTS core; USE DB core; UPSERT state:latest SET nodes=%d, tag=%q, ts=time::now();", nodes, tag)
	req, err := http.NewRequest("POST", u, bytes.NewBufferString(q))
	if err != nil {
		return
	}
	auth := base64.StdEncoding.EncodeToString([]byte("root:LTuoQNAwyf8cQpXT11aS"))
	req.Header.Set("Accept", "application/json")
	req.Header.Set("Content-Type", "text/plain")
	req.Header.Set("Authorization", "Basic "+auth)
	cl := &http.Client{Timeout: 2 * time.Second, Transport: &http.Transport{Proxy: nil}}
	if resp, err := cl.Do(req); err == nil {
		io.Copy(io.Discard, resp.Body)
		resp.Body.Close()
	}
}

// kanSharedNodes возвращает 40 000 узлов GoKAN в разделяемой памяти.
// Один и тот же файл используют Оркестрант и все коконы — это единый
// векторный организм, а не десять независимых копий.
func kanSharedNodes() []float32 {
	size := KanNodes * 4
	f, err := os.OpenFile(KanFile, os.O_CREATE|os.O_RDWR, 0666)
	if err != nil {
		nodes := make([]float32, KanNodes)
		for i := range nodes {
			nodes[i] = float32(0.5 + 0.4*math.Sin(float64(i)*0.1))
		}
		return nodes
	}
	st, err := f.Stat()
	if err != nil {
		return make([]float32, KanNodes)
	}
	fresh := st.Size() < int64(size)
	if fresh {
		_ = f.Truncate(int64(size))
	}
	mem, err := syscall.Mmap(int(f.Fd()), 0, size, syscall.PROT_READ|syscall.PROT_WRITE, syscall.MAP_SHARED)
	if err != nil {
		return make([]float32, KanNodes)
	}
	nodes := unsafe.Slice((*float32)(unsafe.Pointer(&mem[0])), KanNodes)
	if fresh {
		for i := range nodes {
			nodes[i] = float32(0.5 + 0.4*math.Sin(float64(i)*0.1))
		}
	}
	return nodes
}

func attachArenaAndKAN(mux *http.ServeMux, sup *Supervisor) {
	registerDiag(mux, sup)
	registerWebUI(mux)
	arena := newRingArena()
	var mu sync.Mutex
	kan := kanSharedNodes()

	var hb uint64
	go func() {
		for {
			time.Sleep(300 * time.Second)
			atomic.AddUint64(&hb, 1)
		}
	}()

	sig := make(chan os.Signal, 1)
	signal.Notify(sig, syscall.SIGINT, syscall.SIGTERM)
	go func() {
		<-sig
		saveStateDB(len(kan), "graceful_shutdown")
		os.Exit(0)
	}()

	sem := make(chan struct{}, 2)
	mux.HandleFunc("POST /pulse", func(w http.ResponseWriter, r *http.Request) {
		sem <- struct{}{}
		defer func() { <-sem }()

		var in struct{ Text string `json:"text"` }
		_ = json.NewDecoder(r.Body).Decode(&in)
		if in.Text == "" {
			in.Text = "Импульс Матрёшки v2"
		}
		t0 := time.Now()
		slot := -1
		msg := in.Text
		if arena != nil {
			slot = arena.put([]byte(in.Text))
			msg = arena.get(slot)
		}

		hf := fnv.New32a()
		_, _ = hf.Write([]byte(msg))
		v := hf.Sum32()
		bkt := int(v % 256)
		x := float32(v%1000) / 1000.0

		mu.Lock()
		var score float32
		for i := bkt; i < len(kan); i += 256 {
			kan[i] += 0.03 * (x - kan[i])
			score += kan[i]
		}
		mu.Unlock()
		kanUs := time.Since(t0).Microseconds()

		r1 := sup.askPipe("router", msg)
		r2 := sup.askPipe("extract", msg)
		r3 := sup.askPipe("brain", r1+" | "+r2)
		go saveStateDB(len(kan), fmt.Sprintf("slot_%d", slot))

		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		json.NewEncoder(w).Encode(map[string]any{
			"ok":           true,
			"mmap_slot":    slot,
			"hb_ticks":     atomic.LoadUint64(&hb),
			"kan_bucket":   bkt,
			"kan_score":    score,
			"kan_us":       kanUs,
			"total_us":     time.Since(t0).Microseconds(),
			"router_pipe":  r1,
			"extract_pipe": r2,
			"brain_pipe":   r3,
		})
	})
}
