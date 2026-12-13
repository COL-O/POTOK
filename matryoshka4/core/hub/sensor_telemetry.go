package main

import (
	"bufio"
	"encoding/json"
	"fmt"
	"net"
	"net/http"
	"strconv"
	"strings"
	"time"
)

func applySensorTelemetry(raw string) {
	var pkt struct {
		Node string  `json:"node"`
		Temp float64 `json:"temp"`
		RPM  int     `json:"rpm"`
	}
	if err := json.Unmarshal([]byte(strings.TrimSpace(raw)), &pkt); err != nil || strings.TrimSpace(pkt.Node) == "" {
		return
	}
	okMode := pkt.Temp <= 80.0
	if cozo4D.ready {
		cozo4D.mu.Lock()
		_, _ = cozo4D.runQ(`
			?[node_id, slot, valid, ns, title, prop_ok, vec] :=
				*node_slot{node_id, slot, ns, title, vec @ 'NOW'},
				node_id == $nid, slot == 2,
				valid = 'ASSERT', prop_ok = $ok
			:put node_slot { node_id, slot, valid => ns, title, prop_ok, vec }
		`, map[string]any{"nid": pkt.Node, "ok": okMode})
		cozo4D.mu.Unlock()
	}
	world4DECS.PulseQuery(pkt.Node, 0)
	st := "НОРМА -> УРА!"
	if !okMode {
		st = "ПЕРЕГРЕВ -> ПЛАВЛЕНИЕ!"
	}
	recordObserve("sensor_nats", "INFO", fmt.Sprintf("NATS sensors.temp [%s]: %.1f°C (%s)", pkt.Node, pkt.Temp, st), 0)
}

func publishNatsSubject(subj, payload string) error {
	c, err := net.DialTimeout("tcp", "127.0.0.1:4222", 600*time.Millisecond)
	if err != nil {
		return err
	}
	defer c.Close()
	_ = c.SetDeadline(time.Now().Add(1500 * time.Millisecond))
	msg := fmt.Sprintf("CONNECT {\"verbose\":false,\"pedantic\":false}\r\nPUB %s %d\r\n%s\r\n", subj, len(payload), payload)
	_, err = c.Write([]byte(msg))
	return err
}

func startNatsTelemetrySub() {
	for {
		c, err := net.DialTimeout("tcp", "127.0.0.1:4222", 1*time.Second)
		if err != nil {
			time.Sleep(2 * time.Second)
			continue
		}
		_, _ = c.Write([]byte("CONNECT {\"verbose\":false,\"pedantic\":false}\r\nSUB sensors.temp 1\r\n"))
		rd := bufio.NewReader(c)
		for {
			line, err := rd.ReadString('\n')
			if err != nil {
				break
			}
			line = strings.TrimSpace(line)
			if line == "PING" {
				_, _ = c.Write([]byte("PONG\r\n"))
				continue
			}
			if strings.HasPrefix(line, "MSG ") {
				parts := strings.Fields(line)
				if len(parts) >= 4 {
					sz, _ := strconv.Atoi(parts[len(parts)-1])
					if sz > 0 && sz < 65536 {
						buf := make([]byte, sz+2)
						if _, err := rd.Read(buf); err == nil {
							applySensorTelemetry(string(buf[:sz]))
						}
					}
				}
			}
		}
		_ = c.Close()
		time.Sleep(1 * time.Second)
	}
}

func registerSensorTelemetry(mux *http.ServeMux) {
	go func() {
		time.Sleep(30 * time.Second)
		startNatsTelemetrySub()
	}()
	mux.HandleFunc("POST /api/mesh/pub_sensor", func(w http.ResponseWriter, r *http.Request) {
		var in map[string]any
		_ = json.NewDecoder(r.Body).Decode(&in)
		if in == nil {
			in = map[string]any{"node": "tr_07_gear_low", "temp": 91.4, "rpm": 1450}
		}
		b, _ := json.Marshal(in)
		err := publishNatsSubject("sensors.temp", string(b))
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": err == nil, "sent": in})
	})
}
