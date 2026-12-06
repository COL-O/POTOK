package main

import (
	"encoding/json"
	"fmt"
	"net/http"
	"sort"
	"time"
)

// DefaultLifeTracRequirements возвращает стандартный набор слотов для GVCS LifeTrac
func DefaultLifeTracRequirements() []SlotRequirement {
	return []SlotRequirement{
		{
			SlotID:     "engine_slot",
			Category:   "engine",
			MinPowerHP: 25.0,
			InterfaceFilter: map[string]string{
				"flange": "SAE_4",
			},
		},
		{
			SlotID:         "hydraulic_pump_slot",
			Category:       "hydraulics",
			MinPressureBar: 180.0,
			InterfaceFilter: map[string]string{
				"shaft": "spline_13T",
			},
		},
		{
			SlotID:   "chassis_frame_slot",
			Category: "chassis",
		},
		{
			SlotID:   "axle_front_slot",
			Category: "axle",
		},
		{
			SlotID:   "axle_rear_slot",
			Category: "axle",
		},
		{
			SlotID:   "hitch_3point_slot",
			Category: "hitch",
		},
	}
}

// PlanAssemblyOFacT строит оптимальный сборочный план для модели
func (app *AppState) PlanAssemblyOFacT(model string) AssemblyPlan {
	app.mu.Lock()
	defer app.mu.Unlock()

	reqs := DefaultLifeTracRequirements()
	plan := AssemblyPlan{
		PlanID:       fmt.Sprintf("plan-%d", time.Now().UnixNano()),
		TargetModel:  model,
		Status:       "DRAFT",
		Slots:        make(map[string]OFacTCandidate),
		DeficitSlots: make([]string, 0),
		CreatedAt:    time.Now().UTC(),
	}

	totalScore := 0.0
	totalRemanH := 0.0
	usedPassports := make(map[string]bool)

	for _, req := range reqs {
		candidates := make([]OFacTCandidate, 0)

		for _, p := range app.Passports {
			if usedPassports[p.ID] || p.AllocatedToPlan != "" {
				continue
			}

			compat := MatchPassportToSlot(p, req)
			if !compat.Compatible {
				continue
			}

			score := CalculateOFacTScore(p.ConditionPercent, p.DistanceKm, p.RemanTimeHours, compat.TrustScore)
			candidates = append(candidates, OFacTCandidate{
				Passport:      p,
				Compatibility: compat,
				OFacTScore:    score,
			})
		}

		if len(candidates) == 0 {
			plan.DeficitSlots = append(plan.DeficitSlots, req.SlotID)
			continue
		}

		// Сортировка по убыванию OFacT Score
		sort.Slice(candidates, func(i, j int) bool {
			return candidates[i].OFacTScore > candidates[j].OFacTScore
		})

		best := candidates[0]
		plan.Slots[req.SlotID] = best
		usedPassports[best.Passport.ID] = true
		totalScore += best.OFacTScore
		totalRemanH += best.Passport.RemanTimeHours
	}

	plan.TotalScore = totalScore
	plan.TotalRemanH = totalRemanH
	app.Plans[plan.PlanID] = plan
	return plan
}

// HandleOFacTPlan возвращает или генерирует план сборки
func (app *AppState) HandleOFacTPlan(w http.ResponseWriter, r *http.Request) {
	if r.Method == http.MethodPost {
		model := r.URL.Query().Get("model")
		if model == "" {
			model = "GVCS-LIFETRAC-V1"
		}
		plan := app.PlanAssemblyOFacT(model)

		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		json.NewEncoder(w).Encode(plan)
		return
	}

	if r.Method == http.MethodGet {
		app.mu.RLock()
		defer app.mu.RUnlock()

		list := make([]AssemblyPlan, 0, len(app.Plans))
		for _, p := range app.Plans {
			list = append(list, p)
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		json.NewEncoder(w).Encode(list)
		return
	}

	http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
}

// HandleDeficitList возвращает текущий лист дефицита для витрины и соратников
func (app *AppState) HandleDeficitList(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodGet {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}

	app.mu.RLock()
	defer app.mu.RUnlock()

	reqs := DefaultLifeTracRequirements()
	counts := make(map[string]int)
	for _, p := range app.Passports {
		if p.AllocatedToPlan == "" && p.Condition != ConditionScrap && p.RemanStatus != RemanDiscard {
			counts[p.Category]++
		}
	}

	deficitReport := make([]map[string]interface{}, 0)
	for _, req := range reqs {
		avail := counts[req.Category]
		needed := 1
		missing := needed - avail
		if missing < 0 {
			missing = 0
		}
		deficitReport = append(deficitReport, map[string]interface{}{
			"slot_id":    req.SlotID,
			"category":   req.Category,
			"available":  avail,
			"needed":     needed,
			"deficit":    missing,
			"is_deficit": missing > 0,
		})
	}

	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	json.NewEncoder(w).Encode(map[string]interface{}{
		"target_model":   "GVCS-LIFETRAC-V1",
		"checked_at":     time.Now().UTC(),
		"deficit_report": deficitReport,
	})
}
