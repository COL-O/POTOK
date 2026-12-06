// configurator.go — Интерактивный конфигуратор техники и двухконтурный BOM-анализатор (Эталон vs Склад)
// Реализует логику:
// 1. Приём пожеланий мастера/заказчика (интерактивный или текстовый)
// 2. Построение эталонного образа машины (Ideal Target BOM)
// 3. Сопоставление с фактическим наличием на распределённом складе (As-Available Stock BOM)
// 4. Расчёт компромиссного коэффициента (Compromise Score) и генерация адаптеров

package main

import (
	"encoding/json"
	"fmt"
	"net/http"
	"strings"
	"time"
)

// UserWishes — структурированные или текстовые пожелания к машине
type UserWishes struct {
	TargetRole   string  `json:"target_role"`   // "пахота", "погрузка", "строительство", "универсал"
	MinPowerHP   float64 `json:"min_power_hp"`  // требуемая мощность
	DriveType    string  `json:"drive_type"`    // "4WD", "2WD", "track" (гусеницы)
	FrontLoader  bool    `json:"front_loader"`  // нужен ли фронтальный кун/погрузчик
	FreeText     string  `json:"free_text"`     // "Нужен крепкий трактор для целины с гидрозахватом бревен"
}

// BOMItemComparison — сопоставление эталонного узла и узла из наличия
type BOMItemComparison struct {
	SlotID           string            `json:"slot_id"`
	SlotName         string            `json:"slot_name"`
	RequiredCategory string            `json:"category"`
	
	// Эталонный образ (Ideal Blueprint)
	IdealSpec        string            `json:"ideal_spec"`
	IdealPartName    string            `json:"ideal_part_name"`
	IdealCostScore   float64           `json:"ideal_score"`

	// Фактическое наличие на складе (Stock Available)
	StockPassportID  string            `json:"stock_passport_id,omitempty"`
	StockPartName    string            `json:"stock_part_name,omitempty"`
	StockLocation    string            `json:"stock_location,omitempty"`
	StockCondition   string            `json:"stock_condition,omitempty"`
	StockWearPercent float64           `json:"stock_wear_percent,omitempty"`
	
	// Анализ стыковки
	MatchStatus      string            `json:"match_status"` // "PERFECT", "ADAPTER_NEEDED", "COMPROMISE", "DEFICIT"
	AdapterRequired  string            `json:"adapter_required,omitempty"` // например: "Переходная плита SAE-4 -> НШ-32 (плазма 12мм)"
	CompromiseNotes  string            `json:"compromise_notes,omitempty"`
}

// DualBOMPlan — двухконтурный сборочный наряд
type DualBOMPlan struct {
	ConfigID         string              `json:"config_id"`
	MachineModel     string              `json:"machine_model"`
	UserWishes       UserWishes          `json:"user_wishes"`
	IdealTargetScore float64             `json:"ideal_target_score"`  // 100% эталон
	ActualStockScore float64             `json:"actual_stock_score"`  // текущий балл из наличия
	ReadyPercentage  float64             `json:"ready_percentage"`   // процент закрытия склада
	Items            []BOMItemComparison `json:"items"`
	AssemblyRouting  []string            `json:"assembly_routing"`   // пошаговые операции сборки
	DeficitList      []string            `json:"deficit_list"`       // чего не хватает
	GeneratedAt      time.Time           `json:"generated_at"`
}

// ConfigureMachineFromWishes синтезирует сборочный образ по текстовым или структурированным пожеланиям
func (app *AppState) ConfigureMachineFromWishes(wishes UserWishes) DualBOMPlan {
	app.mu.RLock()
	defer app.mu.RUnlock()

	// 1. Разбор пожеланий и выбор базовой модели GVCS
	model := "GVCS-LIFETRAC-V1"
	if wishes.MinPowerHP > 0 && wishes.MinPowerHP < 20.0 || strings.Contains(strings.ToLower(wishes.FreeText), "мини") || strings.Contains(strings.ToLower(wishes.FreeText), "теплиц") {
		model = "GVCS-MICROTRAC-V1"
	} else if strings.Contains(strings.ToLower(wishes.FreeText), "кирпич") || strings.Contains(strings.ToLower(wishes.FreeText), "блок") || wishes.TargetRole == "строительство" {
		model = "GVCS-CEB-PRESS-V1"
	}

	recipe, ok := GVCSRecipes[model]
	if !ok {
		recipe = GVCSRecipes["GVCS-LIFETRAC-V1"]
	}

	plan := DualBOMPlan{
		ConfigID:         fmt.Sprintf("cfg-%d", time.Now().UnixNano()),
		MachineModel:     recipe.ModelID,
		UserWishes:       wishes,
		IdealTargetScore: 100.0,
		GeneratedAt:      time.Now().UTC(),
		AssemblyRouting: []string{
			"1. Сварка трубного шасси и кондукторная проверка диагоналей (±1.5 мм)",
			"2. Установка силового модуля PowerCube на виброопоры",
			"3. Стыковка гидравлического насоса и распределительной секции",
			"4. Монтаж ведущих мостов и гидростатических моторов колёс",
			"5. Опрессовка гидравлики под давлением 180 бар, заправка ВМГЗ",
			"6. Финальные испытания тягового усилия и выдача паспорта Catena-X",
		},
	}

	totalSlots := float64(len(recipe.Slots))
	matchedSlots := 0.0
	actualScoresSum := 0.0

	for _, slot := range recipe.Slots {
		comp := BOMItemComparison{
			SlotID:           slot.SlotID,
			SlotName:         slot.SlotID,
			RequiredCategory: slot.Category,
		}

		// Формируем эталонную спецификацию
		switch slot.Category {
		case "engine":
			comp.IdealPartName = "Дизель Kohler KDW 1003 (30 л.с., чугунный блок, электростартер)"
			comp.IdealSpec = "30 л.с., фланец SAE-4, 3000 об/мин"
			comp.IdealCostScore = 25.0
		case "hydraulics":
			comp.IdealPartName = "Тандемный гидронасос Parker / Bondioli & Pavesi 32+16 см³"
			comp.IdealSpec = "210 бар, шлицы DIN 5482, встроенный клапан"
			comp.IdealCostScore = 25.0
		case "axle":
			comp.IdealPartName = "Тяговый портальный мост ГАЗ-66 с самоблоком"
			comp.IdealSpec = "Передаточное число 6.83, разгруженные полуоси"
			comp.IdealCostScore = 25.0
		case "powercube":
			comp.IdealPartName = "Силовой модуль PowerCube OSE V1 (ДВС 30 л.с. + НШ-32)"
			comp.IdealSpec = "Быстросъёмный куб 4x4\", Quick-Disconnect муфты"
			comp.IdealCostScore = 50.0
		default:
			comp.IdealPartName = fmt.Sprintf("Оригинальный узел категории %s", slot.Category)
			comp.IdealSpec = "Заводской ГОСТ / OSE стандарт"
			comp.IdealCostScore = 15.0
		}

		// Ищем лучшего кандидата на складе
		var bestCandidate *CatenaPartPassport
		var bestCompat CompatibilityResult
		var bestScore float64 = -1.0

		for _, p := range app.Passports {
			if p.AllocatedToPlan == "" && p.Category == slot.Category {
				compat := MatchPassportToSlot(p, slot)
				if compat.Compatible {
					score := CalculateOFacTScore(p.ConditionPercent, p.DistanceKm, p.RemanTimeHours, compat.TrustScore)
					if score > bestScore {
						bestScore = score
						pCopy := p
						bestCandidate = &pCopy
						bestCompat = compat
					}
				}
			}
		}

		if bestCandidate != nil {
			matchedSlots++
			actualScoresSum += bestScore

			comp.StockPassportID = bestCandidate.ID
			comp.StockPartName = bestCandidate.Name
			comp.StockLocation = bestCandidate.Location
			comp.StockCondition = string(bestCandidate.Condition)
			comp.StockWearPercent = bestCandidate.ConditionPercent

			if bestCompat.Type == "DIRECT" {
				comp.MatchStatus = "PERFECT"
				comp.CompromiseNotes = "Прямая посадка без переделок. Готов к сборке."
			} else {
				comp.MatchStatus = "ADAPTER_NEEDED"
				comp.AdapterRequired = bestCompat.AdapterReq
				comp.CompromiseNotes = "Требуется переходная плита (раскрой на плазме)."
			}
		} else {
			comp.MatchStatus = "DEFICIT"
			comp.CompromiseNotes = "На складе отсутствует. Требуется объявить в Valueflows дефицит."
			plan.DeficitList = append(plan.DeficitList, slot.SlotID)
		}

		plan.Items = append(plan.Items, comp)
	}

	if totalSlots > 0 {
		plan.ReadyPercentage = (matchedSlots / totalSlots) * 100.0
		plan.ActualStockScore = actualScoresSum
	}

	return plan
}

// HandleConfigureMachine API эндпоинт
func (app *AppState) HandleConfigureMachine(w http.ResponseWriter, r *http.Request) {
	var wishes UserWishes

	if r.Method == http.MethodPost {
		json.NewDecoder(r.Body).Decode(&wishes)
	} else {
		// Из GET query параметров
		q := r.URL.Query()
		wishes.FreeText = q.Get("text")
		wishes.TargetRole = q.Get("role")
		if q.Get("power") != "" {
			fmt.Sscanf(q.Get("power"), "%f", &wishes.MinPowerHP)
		}
	}

	plan := app.ConfigureMachineFromWishes(wishes)

	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	json.NewEncoder(w).Encode(plan)
}
