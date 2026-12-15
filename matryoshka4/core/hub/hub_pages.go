// hub_pages.go — страницы окна хаба и прокси связей окна.
//
// Нужно, чтобы «живой экран» (hub.html) не упирался в чужие порты напрямую:
// браузер режет межпортовые вызовы (CORS/mixed-content), а Go-рантайм хаба
// раньше знал только сам hub.html — модули и дракон отдавали «404 page not found».
// Python-хаб (hub_server.py) эти маршруты уже умеет; здесь — паритет для Go.
//
//	GET /modules.html, /drakon_4d.html, /assembly_guide.html — статика окна;
//	GET /api/modules   — каталог модулей (module_catalog.json, контракт python-хаба);
//	ANY /proxy/<порт>/<путь> — прокси на 127.0.0.1:<порт> с CORS * (fetch/audio/health).
package main

import (
	"io"
	"net/http"
	"os"
	"strings"
	"time"
)

// registerHubPages статику окна + прокси связей. Вызывается из main() до корневого роута.
func registerHubPages(mux *http.ServeMux) {
	// Настройки модулей (дефолты romашек + перекрытия) — контракт python-хаба.
	registerSettings(mux)

	for _, name := range []string{"modules.html", "drakon_4d.html", "assembly_guide.html"} {
		n := name
		mux.HandleFunc("GET /"+n, func(w http.ResponseWriter, r *http.Request) {
			http.ServeFile(w, r, hubPath(n))
		})
	}

	// Каталог модулей тем же контрактом, что python-хаб (GET /api/modules → JSON-список).
	mux.HandleFunc("GET /api/modules", func(w http.ResponseWriter, r *http.Request) {
		b, err := os.ReadFile(hubPath("module_catalog.json"))
		if err != nil {
			http.Error(w, `{"error":"module_catalog.json не сгенерирован"}`, http.StatusInternalServerError)
			return
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		w.Header().Set("Access-Control-Allow-Origin", "*")
		_, _ = w.Write(b)
	})

	// Прокси окна: /proxy/<порт>/<путь> → http://127.0.0.1:<порт>/<путь>.
	mux.HandleFunc("/proxy/", func(w http.ResponseWriter, r *http.Request) {
		rest := strings.TrimPrefix(r.URL.Path, "/proxy/")
		i := strings.IndexByte(rest, '/')
		if i <= 0 {
			http.Error(w, "bad proxy target", http.StatusBadRequest)
			return
		}
		port, sub := rest[:i], rest[i:]
		for _, c := range port {
			if c < '0' || c > '9' {
				http.Error(w, "bad proxy port", http.StatusBadRequest)
				return
			}
		}
		if r.URL.RawQuery != "" {
			sub += "?" + r.URL.RawQuery
		}

		// CORS-предзапрос (браузер спрашивает до POST/PUT через прокси).
		if r.Method == http.MethodOptions {
			w.Header().Set("Access-Control-Allow-Origin", "*")
			w.Header().Set("Access-Control-Allow-Methods", "GET, POST, PUT, OPTIONS")
			w.Header().Set("Access-Control-Allow-Headers", "Content-Type, Authorization")
			w.WriteHeader(http.StatusNoContent)
			return
		}

		req, err := http.NewRequest(r.Method, "http://127.0.0.1:"+port+sub, r.Body)
		if err != nil {
			http.Error(w, "bad proxy request", http.StatusBadRequest)
			return
		}
		req.Host = "127.0.0.1:" + port
		if ct := r.Header.Get("Content-Type"); ct != "" {
			req.Header.Set("Content-Type", ct)
		}
		if auth := r.Header.Get("Authorization"); auth != "" {
			req.Header.Set("Authorization", auth)
		}

		// Редиректы целевых окон отдаём как есть (не преследуем): логины и переадресации
		// должны остаться внутри целевого приложения, а не схлопываться в прокси.
		client := &http.Client{
			Timeout: 60 * time.Second,
			CheckRedirect: func(_ *http.Request, _ []*http.Request) error {
				return http.ErrUseLastResponse
			},
		}
		resp, err := client.Do(req)
		if err != nil {
			http.Error(w, "proxy: "+err.Error(), http.StatusBadGateway)
			return
		}
		defer func() { _ = resp.Body.Close() }()

		w.Header().Set("Access-Control-Allow-Origin", "*")
		if ct := resp.Header.Get("Content-Type"); ct != "" {
			w.Header().Set("Content-Type", ct)
		}
		if loc := resp.Header.Get("Location"); loc != "" {
			w.Header().Set("Location", loc)
		}
		w.WriteHeader(resp.StatusCode)
		_, _ = io.Copy(w, resp.Body)
	})
}
