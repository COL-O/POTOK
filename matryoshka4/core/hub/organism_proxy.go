package main

import (
	"net/http"
	"net/http/httputil"
	"net/url"
	"os"
	"sync"
)

// organismProxyOnce — регистрируем прокси один раз.
var organismProxyOnce sync.Once

// registerOrganismProxy проксирует выбранные пути Хаба в Организм (:8003).
// Зачем: страница Хаба (:8200) подключает организмовский voice_navigator.js,
// но скрипт зовёт относительные /api/voice/* — без прокси они дают 404 в Хабе,
// и голосовой пульт молчит. Проксируем только точные пути, чтобы не конфликтовать
// с собственными маршрутами Хаба (/api/voice/4d_*, /api/voice/stream, health).
func registerOrganismProxy(mux *http.ServeMux) {
	organismProxyOnce.Do(func() {
		target := os.Getenv("M4_ORGANISM_URL")
		if target == "" {
			target = "http://127.0.0.1:8003"
		}
		u, err := url.Parse(target)
		if err != nil {
			return
		}
		proxy := httputil.NewSingleHostReverseProxy(u)
		proxy.ErrorHandler = func(w http.ResponseWriter, r *http.Request, e error) {
			w.Header().Set("Content-Type", "application/json; charset=utf-8")
			w.WriteHeader(http.StatusBadGateway)
			_, _ = w.Write([]byte(`{"ok":false,"error":"Организм :8003 недоступен"}`))
		}
		proxyHandler := func(w http.ResponseWriter, r *http.Request) {
			proxy.ServeHTTP(w, r)
		}
		// Отдел настроек
		mux.HandleFunc("GET /api/organism/settings", proxyHandler)
		mux.HandleFunc("POST /api/organism/settings", proxyHandler)
		mux.HandleFunc("GET /api/organism/settings/schema", proxyHandler)
		// Голосовой пульт (voice_navigator.js в контексте страницы Хаба)
		mux.HandleFunc("POST /api/voice/command", proxyHandler)
		mux.HandleFunc("POST /api/voice/anticipate", proxyHandler)
		mux.HandleFunc("GET /api/voice/synthesize", proxyHandler)
		mux.HandleFunc("POST /api/voice/synthesize", proxyHandler)
		mux.HandleFunc("GET /api/voice/commands-catalog", proxyHandler)
	})
}
