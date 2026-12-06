package main

import (
	"math"
	"strconv"
	"strings"
)

// MatchPassportToSlot проверяет совместимость узла со слотом техники
func MatchPassportToSlot(p CatenaPartPassport, req SlotRequirement) CompatibilityResult {
	if !strings.EqualFold(p.Category, req.Category) {
		return CompatibilityResult{Compatible: false, Type: "INCOMPATIBLE", TrustScore: 0.0}
	}

	// Отсечение по состоянию: лом (Scrap) или утиль (Discard) нельзя ставить в сборку
	if p.Condition == ConditionScrap || p.RemanStatus == RemanDiscard {
		return CompatibilityResult{Compatible: false, Type: "INCOMPATIBLE", TrustScore: 0.0}
	}

	// Проверка мощности для двигателя
	if req.MinPowerHP > 0 {
		if valStr, ok := p.Interfaces["power_hp"]; ok {
			if hp, err := strconv.ParseFloat(valStr, 64); err == nil && hp < req.MinPowerHP {
				return CompatibilityResult{Compatible: false, Type: "INCOMPATIBLE", TrustScore: 0.2}
			}
		}
	}

	// Проверка давления для гидравлики
	if req.MinPressureBar > 0 {
		if valStr, ok := p.Interfaces["pressure_bar"]; ok {
			if bar, err := strconv.ParseFloat(valStr, 64); err == nil && bar < req.MinPressureBar {
				return CompatibilityResult{Compatible: false, Type: "INCOMPATIBLE", TrustScore: 0.2}
			}
		}
	}

	// Проверка интерфейса (фланец/стыковка)
	needsAdapter := false
	adapterDesc := ""
	for k, reqVal := range req.InterfaceFilter {
		pVal, exists := p.Interfaces[k]
		if !exists {
			needsAdapter = true
			adapterDesc = "Требуется переходная плита: " + k
		} else if !strings.EqualFold(pVal, reqVal) {
			needsAdapter = true
			adapterDesc = "Переходник с " + pVal + " на " + reqVal
		}
	}

	if needsAdapter {
		return CompatibilityResult{
			Compatible: true,
			Type:       "ADAPTER",
			AdapterReq: adapterDesc,
			TrustScore: 0.85,
		}
	}

	return CompatibilityResult{
		Compatible: true,
		Type:       "DIRECT",
		TrustScore: 1.0,
	}
}

// CalculateOFacTScore вычисляет оценку OFacT по формуле из документа:
// Score = C% / (D_km + T_reman + 1.0)
// Прибавляем 1.0 к знаменателю, чтобы избежать деления на ноль при идеальном узле на месте
func CalculateOFacTScore(conditionPercent, distanceKm, remanTimeHours float64, compatScore float64) float64 {
	if conditionPercent <= 0 {
		return 0.0
	}
	denominator := distanceKm + remanTimeHours + 1.0
	rawScore := conditionPercent / denominator
	finalScore := rawScore * compatScore
	return math.Round(finalScore*100) / 100
}
