// constraints.go — Математический решатель ограничений и Poka-Yoke защита от инженерных ошибок
// (Constraint Satisfaction Problem / CSP)
// Проверяет физическую осуществимость сборки: баланс мощности, кинематику 4WD, тепловой баланс

package main

import (
	"encoding/json"
	"fmt"
	"math"
	"net/http"
)

// ConstraintViolation — описание выявленной коллизии или несоответствия
type ConstraintViolation struct {
	Severity    string `json:"severity"`    // "CRITICAL" (запрет сборки), "WARNING" (рекомендация)
	Rule        string `json:"rule"`
	Description string `json:"description"`
	FixAdvice   string `json:"fix_advice"`  // инженерная рекомендация по устранению
}

// ConstraintValidationResult — отчёт решателя ограничений
type ConstraintValidationResult struct {
	Valid      bool                  `json:"valid"`
	Violations []ConstraintViolation `json:"violations"`
}

// ValidateAssemblyConstraints проверяет физическую совместимость выбранных агрегатов
func ValidateAssemblyConstraints(engineHP, pumpLPM, pumpPressureBar, tankVolumeL float64, frontRatio, rearRatio float64) ConstraintValidationResult {
	res := ConstraintValidationResult{Valid: true}

	// 1. ПРАВИЛО МОЩНОСТИ: P * Q / 450 <= Engine_HP
	if pumpLPM > 0 && pumpPressureBar > 0 && engineHP > 0 {
		requiredHP := (pumpPressureBar * pumpLPM) / 450.0
		if requiredHP > engineHP*1.15 {
			res.Valid = false
			res.Violations = append(res.Violations, ConstraintViolation{
				Severity: "CRITICAL",
				Rule:     "HYDRAULIC_POWER_OVERLOAD",
				Description: fmt.Sprintf("Насос требует %.1f л.с. при давлении %.0f бар, а выбранный ДВС выдаёт только %.1f л.с. Двигатель будет глохнуть под нагрузкой!",
					requiredHP, pumpPressureBar, engineHP),
				FixAdvice: fmt.Sprintf("Установите насос меньшей производительности (до %.0f л/мин) либо ДВС мощностью не менее %.0f л.с.",
					(engineHP*450.0)/pumpPressureBar, requiredHP),
			})
		}
	}

	// 2. ПРАВИЛО КИНЕМАТИКИ 4WD: рассогласование передаточных чисел мостов <= 3%
	if frontRatio > 0 && rearRatio > 0 {
		diff := math.Abs(frontRatio/rearRatio - 1.0)
		if diff > 0.03 {
			res.Valid = false
			res.Violations = append(res.Violations, ConstraintViolation{
				Severity: "CRITICAL",
				Rule:     "4WD_KINEMATIC_MISMATCH",
				Description: fmt.Sprintf("Рассогласование передаточных чисел переднего (%.2f) и заднего (%.2f) мостов составляет %.1f%% (допуск не более 3.0%%). Произойдёт разрыв трансмиссии на твёрдом грунте!",
					frontRatio, rearRatio, diff*100.0),
				FixAdvice: "Используйте идентичные мосты из одной донорской машины (например, оба моста ГАЗ-66 или оба УАЗ 4.625) либо выровняйте кинематику диаметром шин.",
			})
		}
	}

	// 3. ПРАВИЛО ГИДРОБАКА: V_tank >= 0.75 * Q_pump
	if pumpLPM > 0 && tankVolumeL > 0 {
		minTank := pumpLPM * 0.75
		if tankVolumeL < minTank {
			res.Violations = append(res.Violations, ConstraintViolation{
				Severity: "WARNING",
				Rule:     "HYDRAULIC_TANK_UNDERSIZED",
				Description: fmt.Sprintf("Объём гидробака (%.0f л) мал для насоса расходом %.0f л/мин (рекомендуется не менее %.0f л). Масло будет перегреваться и пениться.",
					tankVolumeL, pumpLPM, minTank),
				FixAdvice: fmt.Sprintf("Увеличьте объём гидробака до %.0f л либо установите радиатор масляного охлаждения с вентилятором 12V.", minTank),
			})
		}
	}

	return res
}

// HandleConstraintValidation API
func (app *AppState) HandleConstraintValidation(w http.ResponseWriter, r *http.Request) {
	var req struct {
		EngineHP        float64 `json:"engine_hp"`
		PumpLPM         float64 `json:"pump_lpm"`
		PumpPressureBar float64 `json:"pump_pressure_bar"`
		TankVolumeL     float64 `json:"tank_volume_l"`
		FrontRatio      float64 `json:"front_ratio"`
		RearRatio       float64 `json:"rear_ratio"`
	}

	if r.Method == http.MethodPost {
		json.NewDecoder(r.Body).Decode(&req)
	}

	// Дефолтные значения для быстрой демонстрации
	if req.EngineHP == 0 {
		req.EngineHP = 30.0
		req.PumpLPM = 45.0
		req.PumpPressureBar = 180.0
		req.TankVolumeL = 40.0
		req.FrontRatio = 6.83
		req.RearRatio = 6.83
	}

	val := ValidateAssemblyConstraints(req.EngineHP, req.PumpLPM, req.PumpPressureBar, req.TankVolumeL, req.FrontRatio, req.RearRatio)

	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	json.NewEncoder(w).Encode(val)
}
