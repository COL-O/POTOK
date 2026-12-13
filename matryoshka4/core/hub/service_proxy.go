package main

import (
	"net/http"
	"net/http/httputil"
	"net/url"
	"strings"
	"sync"
)

// serviceProxyOnce — регистрируем прокси один раз.
var serviceProxyOnce sync.Once

// registerServiceProxy даёт странице Хаба единые относительные адреса к службам,
// которые не отдают CORS-заголовки (tb-core, VictoriaMetrics, гармонайзер).
// Браузер без этого режет прямые fetch с :8200 на :3300/:8428/:8704,
// и интерфейс показывает ложные ошибки при живых службах.
//
//	/m4/tb/...         -> http://127.0.0.1:3300/...
//	/m4/vm/...         -> http://127.0.0.1:8428/...
//	/m4/harmonizer/... -> http://127.0.0.1:8704/...
//	/m4/organism/...   -> http://127.0.0.1:8003/...
//	/m4/stt/...        -> http://127.0.0.1:8702/...  (настоящий Vosk small-ru, слух)
//	/m4/tts/...        -> http://127.0.0.1:8700/...  (настоящий Silero, речь)
func registerServiceProxy(mux *http.ServeMux) {
	serviceProxyOnce.Do(func() {
		targets := []struct {
			prefix string
			base   string
		}{
			{"/m4/tb/", "http://127.0.0.1:3300/"},
			{"/m4/vm/", "http://127.0.0.1:8428/"},
			{"/m4/harmonizer/", "http://127.0.0.1:8704/"},
			{"/m4/organism/", "http://127.0.0.1:8003/"},
			// Настоящий слух: Vosk small-ru (:8702, voice-input.service).
			// /api/voice/recognize организма — имитация по длительности аудио,
			// распознавать речь через него нельзя.
			{"/m4/stt/", "http://127.0.0.1:8702/"},
			// Настоящий голос: Silero TTS (:8700). /api/voice/synthesize организма
			// отдаёт не речь (плавная огибающая, нет слогов) — для интерфейса не годится.
			{"/m4/tts/", "http://127.0.0.1:8700/"},
		}
		for _, t := range targets {
			prefix, base := t.prefix, t.base
			u, err := url.Parse(base)
			if err != nil {
				continue
			}
			proxy := httputil.NewSingleHostReverseProxy(u)
			director := proxy.Director
			proxy.Director = func(r *http.Request) {
				director(r)
				r.URL.Path = "/" + strings.TrimPrefix(r.URL.Path, prefix)
				r.URL.RawPath = "/" + strings.TrimPrefix(r.URL.RawPath, prefix)
				if r.Header.Get("X-Forwarded-Prefix") == "" {
					r.Header.Set("X-Forwarded-Prefix", prefix)
				}
			}
			proxy.ErrorHandler = func(w http.ResponseWriter, r *http.Request, e error) {
				w.Header().Set("Content-Type", "application/json; charset=utf-8")
				w.WriteHeader(http.StatusBadGateway)
				_, _ = w.Write([]byte(`{"ok":false,"error":"служба за ` + prefix + ` недоступна"}`))
			}
			mux.HandleFunc(prefix, proxy.ServeHTTP)
		}
	})
}
