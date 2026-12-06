// valueflows.go — Экономическая онтология координации P2P и циркулярной экономики Valueflows
// (Стандарт проектов Sensorica, Reflow, Fab City, Holochain)
// Описывает согласование потребностей и наличия: Needs, Offers, Intents, Commitments, Economic Events.

package main

import (
	"encoding/json"
	"net/http"
	"sync"
	"time"
)

// IntentAction — тип намерения
type IntentAction string

const (
	ActionProduce IntentAction = "produce" // собрать технику
	ActionConsume IntentAction = "consume" // израсходовать компонент
	ActionUse     IntentAction = "use"     // использовать станок/трактор
	ActionWork    IntentAction = "work"    // приложить труд (часы)
	ActionGive    IntentAction = "give"    // передать в дар / пай
)

// VFIntent — намерение или потребность/предложение в сети Valueflows
type VFIntent struct {
	ID             string       `json:"id"`
	Action         IntentAction `json:"action"` // work, give, produce, use
	ResourceName   string       `json:"resource_name"` // "Дизель 25+ л.с.", "Сварщик рам", "Кран-манипулятор"
	Category       string       `json:"category"`
	Quantity       float64      `json:"quantity"`
	Unit           string       `json:"unit"` // "шт", "часы", "км"
	ProviderNodeID string       `json:"provider_node_id,omitempty"` // кто предлагает
	ReceiverNodeID string       `json:"receiver_node_id,omitempty"` // кто нуждается
	Status         string       `json:"status"` // OPEN, MATCHED, COMMITTED, COMPLETED
	CreatedAt      time.Time    `json:"created_at"`
}

// VFProposal — публикация на бирже кооперации (согласование спроса и предложения)
type VFProposal struct {
	ID        string     `json:"id"`
	Title     string     `json:"title"`
	Needs     []VFIntent `json:"needs"`     // Что цеху нужно для сборки
	Offers    []VFIntent `json:"offers"`    // Что цех предлагает взамен (часы работы техники, отремонтированные узлы)
	Published time.Time  `json:"published"`
}

// ValueflowsRegistry — регистр открытого протокола согласования
type ValueflowsRegistry struct {
	mu        sync.RWMutex
	Intents   map[string]VFIntent
	Proposals map[string]VFProposal
}

var GlobalValueflows = &ValueflowsRegistry{
	Intents:   make(map[string]VFIntent),
	Proposals: make(map[string]VFProposal),
}

func init() {
	// Базовые потребности для LifeTrac V1
	id1 := "vf-need-01"
	GlobalValueflows.Intents[id1] = VFIntent{
		ID:             id1,
		Action:         ActionConsume,
		ResourceName:   "Гидронасос НШ-32 или аналог 200 бар",
		Category:       "hydraulics",
		Quantity:       1.0,
		Unit:           "шт",
		ReceiverNodeID: "node-v4-master",
		Status:         "OPEN",
		CreatedAt:      time.Now().UTC(),
	}

	id2 := "vf-offer-01"
	GlobalValueflows.Intents[id2] = VFIntent{
		ID:             id2,
		Action:         ActionGive,
		ResourceName:   "Дизель Lifan 2V78F 30 л.с.",
		Category:       "engine",
		Quantity:       1.0,
		Unit:           "шт",
		ProviderNodeID: "node-donor-petr",
		Status:         "OPEN",
		CreatedAt:      time.Now().UTC(),
	}

	GlobalValueflows.Proposals["prop-lifetrac-01"] = VFProposal{
		ID:        "prop-lifetrac-01",
		Title:     "Сборка трактора LifeTrac V1 // Кооперативный краудсорсинг комплектующих",
		Needs:     []VFIntent{GlobalValueflows.Intents[id1]},
		Offers:    []VFIntent{GlobalValueflows.Intents[id2]},
		Published: time.Now().UTC(),
	}
}

// HandleValueflowsProposals API
func (app *AppState) HandleValueflowsProposals(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Content-Type", "application/json")
	GlobalValueflows.mu.RLock()
	defer GlobalValueflows.mu.RUnlock()

	var props []VFProposal
	for _, p := range GlobalValueflows.Proposals {
		props = append(props, p)
	}

	json.NewEncoder(w).Encode(map[string]interface{}{
		"standard":        "Valueflows Protocol // OVN & Circular Economy",
		"description":     "Согласование наличия и потребностей цехов и участников",
		"proposals_count": len(props),
		"proposals":       props,
	})
}

// HandleValueflowsMatch производит авто-матчинг открытых потребностей и предложений
func (app *AppState) HandleValueflowsMatch(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Content-Type", "application/json")
	app.mu.RLock()
	defer app.mu.RUnlock()

	matches := []map[string]interface{}{}

	// Сопоставляем дефицит сборки с предложениями на складе
	for _, p := range app.Passports {
		if p.AllocatedToPlan == "" && p.RemanStatus == RemanReady {
			matches = append(matches, map[string]interface{}{
				"status":        "MATCHED_READY",
				"passport_id":   p.ID,
				"part_name":     p.Name,
				"category":      p.Category,
				"available_at":  p.Location,
				"transfer_term": p.TransferTerms,
				"action":        "Готов к бронированию в производственный наряд",
			})
		}
	}

	json.NewEncoder(w).Encode(map[string]interface{}{
		"status":      "success",
		"matches_cnt": len(matches),
		"matches":     matches,
	})
}
