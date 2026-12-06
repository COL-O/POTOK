package main

import (
	"encoding/json"
	"fmt"
	"net/http"
	"strings"
	"time"
)

// HandlePassportsListCreate обрабатывает GET (список с фильтрами) и POST (создание)
func (app *AppState) HandlePassportsListCreate(w http.ResponseWriter, r *http.Request) {
	switch r.Method {
	case http.MethodGet:
		app.mu.RLock()
		defer app.mu.RUnlock()

		catFilter := r.URL.Query().Get("category")
		condFilter := r.URL.Query().Get("condition")
		availOnly := r.URL.Query().Get("available_only") == "true"

		list := make([]CatenaPartPassport, 0, len(app.Passports))
		for _, p := range app.Passports {
			if catFilter != "" && !strings.EqualFold(p.Category, catFilter) {
				continue
			}
			if condFilter != "" && !strings.EqualFold(string(p.Condition), condFilter) {
				continue
			}
			if availOnly && p.AllocatedToPlan != "" {
				continue
			}
			list = append(list, p)
		}

		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		json.NewEncoder(w).Encode(map[string]interface{}{
			"count": len(list),
			"items": list,
		})

	case http.MethodPost:
		var p CatenaPartPassport
		if err := json.NewDecoder(r.Body).Decode(&p); err != nil {
			http.Error(w, "Invalid JSON: "+err.Error(), http.StatusBadRequest)
			return
		}

		if p.Name == "" || p.Category == "" {
			http.Error(w, "Fields 'name' and 'category' are required", http.StatusBadRequest)
			return
		}

		app.mu.Lock()
		now := time.Now().UTC()
		if p.ID == "" {
			p.ID = fmt.Sprintf("pass-%d", now.UnixNano())
		}
		if p.CatenaID == "" {
			p.CatenaID = fmt.Sprintf("CX-%s-%d", strings.ToUpper(p.Category), now.Unix()%100000)
		}
		if p.Condition == "" {
			p.Condition = ConditionUsed
		}
		if p.RemanStatus == "" {
			p.RemanStatus = RemanInspection
		}
		if p.Interfaces == nil {
			p.Interfaces = make(map[string]string)
		}
		p.CreatedAt = now
		p.UpdatedAt = now
		p.OwnerNodeID = app.Node.NodeID

		app.Passports[p.ID] = p

		// Записываем в op-log для синхронизации
		payloadBytes, _ := json.Marshal(p)
		app.recordOpLogLocked("PASSPORT_PUT", string(payloadBytes))

		app.mu.Unlock()

		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		w.WriteHeader(http.StatusCreated)
		json.NewEncoder(w).Encode(p)

	default:
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
	}
}

// HandlePassportByID обрабатывает GET и PUT для отдельного паспорта
func (app *AppState) HandlePassportByID(w http.ResponseWriter, r *http.Request) {
	id := strings.TrimPrefix(r.URL.Path, "/api/v1/passports/")
	if id == "" {
		http.Error(w, "Missing ID", http.StatusBadRequest)
		return
	}

	switch r.Method {
	case http.MethodGet:
		app.mu.RLock()
		p, exists := app.Passports[id]
		app.mu.RUnlock()

		if !exists {
			http.Error(w, "Passport not found", http.StatusNotFound)
			return
		}

		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		json.NewEncoder(w).Encode(p)

	case http.MethodPut:
		var patch CatenaPartPassport
		if err := json.NewDecoder(r.Body).Decode(&patch); err != nil {
			http.Error(w, "Invalid JSON: "+err.Error(), http.StatusBadRequest)
			return
		}

		app.mu.Lock()
		cur, exists := app.Passports[id]
		if !exists {
			app.mu.Unlock()
			http.Error(w, "Passport not found", http.StatusNotFound)
			return
		}

		if patch.Name != "" {
			cur.Name = patch.Name
		}
		if patch.Category != "" {
			cur.Category = patch.Category
		}
		if patch.Condition != "" {
			cur.Condition = patch.Condition
		}
		if patch.RemanStatus != "" {
			cur.RemanStatus = patch.RemanStatus
		}
		if patch.ConditionPercent > 0 {
			cur.ConditionPercent = patch.ConditionPercent
		}
		if patch.RemanTimeHours >= 0 {
			cur.RemanTimeHours = patch.RemanTimeHours
		}
		if patch.DistanceKm >= 0 {
			cur.DistanceKm = patch.DistanceKm
		}
		if patch.Location != "" {
			cur.Location = patch.Location
		}
		if patch.TransferTerms != "" {
			cur.TransferTerms = patch.TransferTerms
		}
		if patch.Interfaces != nil {
			cur.Interfaces = patch.Interfaces
		}
		cur.UpdatedAt = time.Now().UTC()
		app.Passports[id] = cur

		payloadBytes, _ := json.Marshal(cur)
		app.recordOpLogLocked("PASSPORT_PUT", string(payloadBytes))

		app.mu.Unlock()

		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		json.NewEncoder(w).Encode(cur)

	default:
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
	}
}
