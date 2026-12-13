package main

// organism_bus.go — единая потоковая шина Матрёшки-3.
//
// Каждое значимое событие организма (старт/остановка отдела, запрос к модели,
// ответ модели, публикация COL-образа, рост колонии GoKAN) проходит через
// центральный узел :8200. Событие:
//   1) сохраняется в кольцевой буфер (последние 400);
//   2) рассылается всем SSE-подписчикам GET /api/v3/stream;
//   3) публикуется в NATS subject "mtr.<topic>";
//   4) пишется в журнал OpenObserve-моста.
//
// Коконы публикуют свои события прямо в NATS (publishNatsSubject), hub их
// принимает подпиской SUB mtr.> и вливает в общий поток — так все отделы
// видят один поток обмена, а не десять изолированных копий.

import (
	"bufio"
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"sort"
	"strconv"
	"strings"
	"sync"
	"time"
)

type OrgEvent struct {
	ID      int64  `json:"id"`
	TS      string `json:"ts"`
	From    string `json:"from"`
	Topic   string `json:"topic"`
	Payload any    `json:"payload"`
}

type OrganismBus struct {
	mu      sync.RWMutex
	next    int64
	ring    []OrgEvent
	subs    map[chan OrgEvent]struct{}
	members map[string]MemberInfo
}

// MemberInfo — участник единой сети организма: кокон или сам hub.
// Помимо портов и модели он несёт сводку своих общих баз, чтобы сеть
// знала, у кого какие данные есть и насколько они свежие.
type MemberInfo struct {
	Dept      string         `json:"dept"`
	Title     string         `json:"title"`
	HTTPPort  int            `json:"http_port"`
	LLMPort   int            `json:"llm_port"`
	Model     string         `json:"model"`
	PID       int            `json:"pid"`
	Bases     map[string]any `json:"bases"`
	Kan       map[string]any `json:"kan"`
	FirstSeen string         `json:"first_seen"`
	LastSeen  string         `json:"last_seen"`
	Hits      int            `json:"hits"`
}

var orgBus = &OrganismBus{subs: map[chan OrgEvent]struct{}{}, members: map[string]MemberInfo{}}

func (b *OrganismBus) broadcastLocked(ev OrgEvent) []chan OrgEvent {
	b.ring = append(b.ring, ev)
	if len(b.ring) > 400 {
		b.ring = b.ring[len(b.ring)-400:]
	}
	subs := make([]chan OrgEvent, 0, len(b.subs))
	for ch := range b.subs {
		subs = append(subs, ch)
	}
	return subs
}

func deliver(subs []chan OrgEvent, ev OrgEvent) {
	for _, ch := range subs {
		select {
		case ch <- ev:
		default: // медленный подписчик не должен тормозить организм
		}
	}
}

// emitLocal добавляет событие в общий поток без публикации в NATS.
func (b *OrganismBus) emitLocal(from, topic string, payload any) OrgEvent {
	// Живая сеть слушает поток: событие рождает волну в GoKAN и подсветку.
	if wave := kanWaveForText(topic, payloadText(payload)); wave != nil {
		payload = attachKanWave(payload, wave)
	}
	b.mu.Lock()
	b.next++
	ev := OrgEvent{ID: b.next, TS: time.Now().Format("15:04:05.000"), From: from, Topic: topic, Payload: payload}
	subs := b.broadcastLocked(ev)
	b.mu.Unlock()
	deliver(subs, ev)
	return ev
}

// emitFromNats принимает событие из NATS, отбрасывая уже известные ID —
// так собственные события hub не дублируются после круга через брокер.
func (b *OrganismBus) emitFromNats(ev OrgEvent) {
	b.mu.Lock()
	for i := len(b.ring) - 1; i >= 0; i-- {
		if b.ring[i].ID == ev.ID && ev.ID != 0 {
			b.mu.Unlock()
			return
		}
	}
	if ev.ID == 0 {
		b.next++
		ev.ID = b.next
	} else if ev.ID > b.next {
		b.next = ev.ID
	}
	if ev.TS == "" {
		ev.TS = time.Now().Format("15:04:05.000")
	}
	subs := b.broadcastLocked(ev)
	b.mu.Unlock()
	deliver(subs, ev)
	if ev.Topic == "bases.hello" {
		b.applyMember(ev.Payload)
	}
	if ev.Topic == "col.obraz" {
		applyColScheme(ev.From, ev.Payload)
	}
	if ev.Topic == "kan.field" {
		applyKanField(ev.From, ev.Payload)
	}
}

// Emit — публичное событие организма: локально + NATS + журнал.
func (b *OrganismBus) Emit(from, topic string, payload any) OrgEvent {
	ev := b.emitLocal(from, topic, payload)
	if topic == "bases.hello" {
		b.applyMember(payload)
	}
	if topic == "col.obraz" {
		applyColScheme(from, payload)
	}
	if topic == "kan.field" {
		applyKanField(from, payload)
	}
	if raw, err := json.Marshal(ev); err == nil {
		_ = publishNatsSubject("mtr."+topic, string(raw))
	}
	recordObserve("organism", "INFO", fmt.Sprintf("[%s] %s", from, topic), 0)
	return ev
}

func (b *OrganismBus) applyMember(payload any) {
	raw, err := json.Marshal(payload)
	if err != nil {
		return
	}
	var m MemberInfo
	if json.Unmarshal(raw, &m) != nil || m.Dept == "" {
		return
	}
	now := time.Now().Format("15:04:05")
	b.mu.Lock()
	if old, ok := b.members[m.Dept]; ok {
		m.FirstSeen = old.FirstSeen
		m.Hits = old.Hits + 1
	} else {
		m.FirstSeen = now
	}
	m.LastSeen = now
	b.members[m.Dept] = m
	b.mu.Unlock()
	if m.Kan != nil {
		applyKanField(m.Dept, map[string]any{"dept": m.Dept, "kan": m.Kan})
	}
}

func (b *OrganismBus) Members() []MemberInfo {
	b.mu.RLock()
	defer b.mu.RUnlock()
	out := make([]MemberInfo, 0, len(b.members))
	for _, m := range b.members {
		out = append(out, m)
	}
	sort.Slice(out, func(i, j int) bool { return out[i].Dept < out[j].Dept })
	return out
}

func (b *OrganismBus) Recent(n int) []OrgEvent {
	b.mu.RLock()
	defer b.mu.RUnlock()
	if n <= 0 || n > len(b.ring) {
		n = len(b.ring)
	}
	out := make([]OrgEvent, n)
	copy(out, b.ring[len(b.ring)-n:])
	return out
}

func (b *OrganismBus) subscribe() chan OrgEvent {
	ch := make(chan OrgEvent, 64)
	b.mu.Lock()
	b.subs[ch] = struct{}{}
	b.mu.Unlock()
	return ch
}

func (b *OrganismBus) unsubscribe(ch chan OrgEvent) {
	b.mu.Lock()
	delete(b.subs, ch)
	b.mu.Unlock()
}

// startNatsOrganismSub слушает все события отделов в NATS (mtr.>) и вливает
// их в единый поток hub. Собственные события hub не дублируются.
func startNatsOrganismSub() {
	for {
		c, err := net.DialTimeout("tcp", "127.0.0.1:4222", 1*time.Second)
		if err != nil {
			time.Sleep(2 * time.Second)
			continue
		}
		_, _ = c.Write([]byte("CONNECT {\"verbose\":false,\"pedantic\":false}\r\nSUB mtr.> 1\r\n"))
		rd := bufio.NewReader(c)
		for {
			line, err := rd.ReadString('\n')
			if err != nil {
				break
			}
			if !strings.HasPrefix(line, "MSG ") {
				continue
			}
			parts := strings.Fields(line)
			if len(parts) < 4 {
				continue
			}
			size, _ := strconv.Atoi(parts[3])
			body := make([]byte, size+2)
			if _, err := io.ReadFull(rd, body); err != nil {
				break
			}
			var ev OrgEvent
			if json.Unmarshal(bytes.TrimSpace(body), &ev) != nil {
				continue
			}
			// hub уже добавил свои события локально — из NATS их не дублируем
			if ev.From == "hub" {
				continue
			}
			orgBus.emitFromNats(ev)
		}
		_ = c.Close()
		time.Sleep(2 * time.Second)
	}
}

func fileBrief(p string) map[string]any {
	st, err := os.Stat(p)
	if err != nil {
		return map[string]any{"present": false}
	}
	return map[string]any{"present": true, "size_mb": st.Size() / (1024 * 1024), "mtime": st.ModTime().Format("01-02 15:04")}
}

func registerOrganismBus(mux *http.ServeMux) {
	go startNatsOrganismSub()

	// hub тоже участник сети — объявляет свои базы
	go func() {
		time.Sleep(3 * time.Second)
		orgBus.Emit("hub", "bases.hello", map[string]any{
			"dept": "main_hub", "title": "Оркестрант Матрёшки-3", "http_port": 8200,
			"llm_port": 0, "model": "hub", "pid": os.Getpid(),
			"bases": map[string]any{
				"native_snapshot_40k_gokan": fileBrief(hubPath("native_db/snapshot.json")),
				"cozo_4d_hypergraph":        fileBrief(hubPath("native_db/cozo_4d.db")),
			},
			"kan": hubKanField(),
		})
	}()

	mux.HandleFunc("GET /api/v3/members", func(w http.ResponseWriter, r *http.Request) {
		ms := orgBus.Members()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "count": len(ms), "members": ms})
	})
	mux.HandleFunc("POST /api/v3/member", func(w http.ResponseWriter, r *http.Request) {
		var m MemberInfo
		if err := json.NewDecoder(r.Body).Decode(&m); err != nil || m.Dept == "" {
			http.Error(w, "dept required", 400)
			return
		}
		orgBus.applyMember(m)
		// оповещаем подписчиков, что сеть пополнилась
		orgBus.emitLocal("hub", "bases.join", map[string]any{"dept": m.Dept, "http_port": m.HTTPPort, "llm_port": m.LLMPort, "model": m.Model})
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "dept": m.Dept})
	})

	mux.HandleFunc("GET /api/v3/bus", func(w http.ResponseWriter, r *http.Request) {
		n, _ := strconv.Atoi(r.URL.Query().Get("n"))
		if n <= 0 {
			n = 50
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "events": orgBus.Recent(n)})
	})

	mux.HandleFunc("POST /api/v3/emit", func(w http.ResponseWriter, r *http.Request) {
		var in struct {
			From    string `json:"from"`
			Topic   string `json:"topic"`
			Payload any    `json:"payload"`
		}
		_ = json.NewDecoder(r.Body).Decode(&in)
		if in.From == "" {
			in.From = "external"
		}
		if in.Topic == "" {
			http.Error(w, "topic required", 400)
			return
		}
		ev := orgBus.Emit(in.From, in.Topic, in.Payload)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "event": ev})
	})

	mux.HandleFunc("GET /api/v3/stream", func(w http.ResponseWriter, r *http.Request) {
		fl, ok := w.(http.Flusher)
		if !ok {
			http.Error(w, "streaming unsupported", 500)
			return
		}
		w.Header().Set("Content-Type", "text/event-stream; charset=utf-8")
		w.Header().Set("Cache-Control", "no-cache")
		w.Header().Set("Connection", "keep-alive")
		w.Header().Set("X-Accel-Buffering", "no")
		w.WriteHeader(200)

		ch := orgBus.subscribe()
		defer orgBus.unsubscribe(ch)

		write := func(ev OrgEvent) bool {
			b, err := json.Marshal(ev)
			if err != nil {
				return true
			}
			if _, err := fmt.Fprintf(w, "event: org\ndata: %s\n\n", b); err != nil {
				return false
			}
			fl.Flush()
			return true
		}

		// догоняющий повтор последних событий
		for _, ev := range orgBus.Recent(30) {
			if !write(ev) {
				return
			}
		}

		hb := time.NewTicker(15 * time.Second)
		defer hb.Stop()
		for {
			select {
			case <-r.Context().Done():
				return
			case ev := <-ch:
				if !write(ev) {
					return
				}
			case <-hb.C:
				if _, err := fmt.Fprint(w, ": heartbeat\n\n"); err != nil {
					return
				}
				fl.Flush()
			}
		}
	})
}
