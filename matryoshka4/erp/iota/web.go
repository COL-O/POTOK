// Package main — web.go: Обработчики веб-интерфейса IOTA-SDK.
package main

import (
	"fmt"
	"net/http"
	"os"
)

type WebHandler struct {
	Store   *Store
	Cola    *ColaSymbiosis
	Budding *BuddingEngine
}

func NewWebHandler(store *Store, cola *ColaSymbiosis, budding *BuddingEngine) *WebHandler {
	return &WebHandler{
		Store:   store,
		Cola:    cola,
		Budding: budding,
	}
}

func (h *WebHandler) RegisterRoutes(mux *http.ServeMux) {
	mux.HandleFunc("/login", h.handleLogin)
	mux.HandleFunc("/iota/login", h.handleLogin)
	mux.HandleFunc("/", h.handleDashboard)
}

func (h *WebHandler) handleLogin(w http.ResponseWriter, r *http.Request) {
	candidates := []string{
		"matryoshka4/erp/iota/web/login.html",
		"/home/user/POTOK/matryoshka4/erp/iota/web/login.html",
		"web/login.html",
	}
	for _, p := range candidates {
		if content, err := os.ReadFile(p); err == nil && len(content) > 0 {
			w.Header().Set("Content-Type", "text/html; charset=utf-8")
			w.WriteHeader(http.StatusOK)
			_, _ = w.Write(content)
			return
		}
	}

	w.Header().Set("Content-Type", "text/html; charset=utf-8")
	w.WriteHeader(http.StatusOK)
	fmt.Fprint(w, `<!DOCTYPE html><html><head><title>IOTA-SDK Login</title></head><body><h2>IOTA-SDK ERP Login</h2><p>Режим: Автономный симбиоз с COL-A</p></body></html>`)
}

func (h *WebHandler) handleDashboard(w http.ResponseWriter, r *http.Request) {
	if r.URL.Path != "/" && r.URL.Path != "/iota/" && r.URL.Path != "/iota" {
		http.NotFound(w, r)
		return
	}

	candidates := []string{
		"matryoshka4/erp/iota/web/index.html",
		"/home/user/POTOK/matryoshka4/erp/iota/web/index.html",
		"web/index.html",
	}
	for _, p := range candidates {
		if content, err := os.ReadFile(p); err == nil && len(content) > 0 {
			w.Header().Set("Content-Type", "text/html; charset=utf-8")
			w.WriteHeader(http.StatusOK)
			_, _ = w.Write(content)
			return
		}
	}

	w.Header().Set("Content-Type", "text/html; charset=utf-8")
	w.WriteHeader(http.StatusOK)
	fmt.Fprint(w, `<!DOCTYPE html><html><head><title>IOTA-SDK ERP</title></head><body><h2>IOTA-SDK ERP 4.0 Dashboard</h2></body></html>`)
}
