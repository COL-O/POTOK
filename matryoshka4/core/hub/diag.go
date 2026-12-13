package main

import (
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"runtime"
	"strings"
)

func registerDiag(mux *http.ServeMux, sup *Supervisor) {
	mux.HandleFunc("GET /diag", func(w http.ResponseWriter, r *http.Request) {
		var m runtime.MemStats
		runtime.ReadMemStats(&m)
		memInfo, _ := os.ReadFile("/proc/meminfo")
		availMB, swapFreeMB := 0, 0
		for _, line := range strings.Split(string(memInfo), "\n") {
			if strings.HasPrefix(line, "MemAvailable:") {
				var v int
				_, _ = fmt.Sscanf(line, "MemAvailable: %d", &v)
				availMB = v / 1024
			}
			if strings.HasPrefix(line, "SwapFree:") {
				var v int
				_, _ = fmt.Sscanf(line, "SwapFree: %d", &v)
				swapFreeMB = v / 1024
			}
		}
		sup.mu.RLock()
		workersCount := len(sup.Workers)
		sup.mu.RUnlock()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		json.NewEncoder(w).Encode(map[string]any{
			"ok":             true,
			"go_alloc_mb":    m.Alloc / 1024 / 1024,
			"sys_avail_mb":   availMB,
			"swap_free_mb":   swapFreeMB,
			"active_workers": workersCount,
			"watchdog_sec":   18,
		})
	})
}
