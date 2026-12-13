package main

import (
	"encoding/json"; "fmt"; "log"; "net/http"; "os"; "os/exec"; "strconv"; "strings"; "sync"; "time"
)

type SanitarReport struct {
	Time      string   `json:"time"`
	FreeMemMB int      `json:"free_mem_mb"`
	HoldMode  bool     `json:"hold_mode"`
	Actions   []string `json:"actions"`
}

var (
	sanMu   sync.RWMutex
	lastRep SanitarReport
)

func getFreeMemMB() int {
	b, err := os.ReadFile("/proc/meminfo")
	if err != nil { return 1500 }
	for _, ln := range strings.Split(string(b), "\n") {
		if after, ok := strings.CutPrefix(ln, "MemAvailable:"); ok {
			var kb int
			_, _ = fmt.Sscanf(after, "%d", &kb)
			if kb > 0 { return kb / 1024 }
		}
	}
	return 1500
}

func freeOwnPort(port int) string {
	out, _ := exec.Command("ss", "-tlpn").Output()
	myPID := strconv.Itoa(os.Getpid())
	target := fmt.Sprintf(":%d ", port)
	for _, ln := range strings.Split(string(out), "\n") {
		if strings.Contains(ln, target) {
			if _, after, ok := strings.Cut(ln, "pid="); ok {
				pid, _, _ := strings.Cut(after, ",")
				if pid != "" && pid != myPID {
					_ = exec.Command("kill", "-TERM", pid).Run()
					time.Sleep(350 * time.Millisecond)
					return fmt.Sprintf("Освобождён порт :%d (PID %s)", port, pid)
				}
			}
		}
	}
	return ""
}

func awakenSelf() {
	if _, err := os.Stat("/tmp/matryoshka_hold"); err == nil {
		log.Println("SANITAR: /tmp/matryoshka_hold активен, ручной режим")
		return
	}
	for _, port := range []int{8097, 18096} {
		if a := freeOwnPort(port); a != "" { log.Println("SANITAR [Оболочка]:", a) }
	}
}

func startNeighborWatchdog(mux *http.ServeMux) {
	mux.HandleFunc("GET /api/sanitar/status", func(w http.ResponseWriter, r *http.Request) {
		sanMu.RLock(); rep := lastRep; sanMu.RUnlock()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(rep)
	})

	go func() {
		time.Sleep(4 * time.Second)
		for {
			_, hold := os.Stat("/tmp/matryoshka_hold")
			var acts []string
			if hold != nil {
				carOut, _ := exec.Command("systemctl", "is-active", "varanasi-carousel-llm").Output()
				if strings.TrimSpace(string(carOut)) != "active" {
					// Матрёшка v3 управляет собственными портами :18301..:18310 без автоподъёма v2
				}
				for _, svc := range []string{"amber-lfm", "amber-voice-bridge", "amber-companion"} {
					if out, _ := exec.Command("systemctl", "is-active", svc).Output(); strings.TrimSpace(string(out)) == "active" {
						_ = exec.Command("systemctl", "stop", svc).Run()
						acts = append(acts, "Выгружен дублёр: "+svc)
					}
				}
				if out, _ := exec.Command("pgrep", "-f", "voice_gateway").Output(); len(strings.TrimSpace(string(out))) > 0 {
					_ = exec.Command("pkill", "-f", "voice_gateway").Run()
					acts = append(acts, "Выгружен лишний voice_gateway (:8711)")
				}
				if getFreeMemMB() < 1800 {
					// :1237 (minilm) НЕ освобождаем: это эмбеддер памяти Graphiti.
					// Его остановка ломает запись журнала и поиск смыслов (проверено 28.11.2026).
					for _, p := range []int{8101} {
						if msg := freeOwnPort(p); msg != "" { acts = append(acts, "Дефицит ОЗУ (<1800 МБ): "+msg) }
					}
				}
			}
			sanMu.Lock()
			lastRep = SanitarReport{Time: time.Now().Format("15:04:05"), FreeMemMB: getFreeMemMB(), HoldMode: hold == nil, Actions: acts}
			sanMu.Unlock()
			for _, a := range acts { log.Println("SANITAR [Облако]:", a) }
			time.Sleep(30 * time.Second)
		}
	}()
}
