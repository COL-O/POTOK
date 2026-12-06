// interfaces.go — Реестр стандартизированных промышленных интерфейсов стыковки (Port/Interface Registry)
// Включает геометрические параметры фланцев (SAE, ГОСТ НШ, ДВС Lifan/Honda), валов и шлицев

package main

import (
	"encoding/json"
	"net/http"
)

// MechanicalFlange — параметры посадочного фланца
type MechanicalFlange struct {
	ID          string  `json:"id"`
	Standard    string  `json:"standard"`      // "SAE", "GOST_NSH", "SMALL_GAS_ENGINE", "AUTO_BELL"
	PilotDiaMM  float64 `json:"pilot_dia_mm"`  // диаметр центрирующего буртика
	PCDMM       float64 `json:"pcd_mm"`        // диаметр расположения центров крепежных отверстий
	HolesCount  int     `json:"holes_count"`   // количество крепежных отверстий
	HoleDiaMM   float64 `json:"hole_dia_mm"`   // диаметр отверстия под болт
	Thread      string  `json:"thread"`        // резьба (М10, М12, 3/8"-16)
	Description string  `json:"description"`
}

// ShaftInterface — параметры стыковочного вала
type ShaftInterface struct {
	ID          string  `json:"id"`
	Type        string  `json:"type"`          // "spline", "keyed", "taper"
	OuterDiaMM  float64 `json:"outer_dia_mm"`  // наружный диаметр вала
	Splines     int     `json:"splines"`       // число шлицев (0 если цилиндр со шпонкой)
	KeyWidthMM  float64 `json:"key_width_mm"`  // ширина шпонки
	Description string  `json:"description"`
}

// Базовая библиотека стандартизованных фланцев
var FlangeStandards = map[string]MechanicalFlange{
	"SAE_4": {
		ID:          "SAE_4",
		Standard:    "SAE",
		PilotDiaMM:  361.95,
		PCDMM:       381.0,
		HolesCount:  12,
		HoleDiaMM:   11.0,
		Thread:      "M10",
		Description: "Колокол маховика дизельных двигателей малой/средней мощности (Kohler, Yanmar, Lifan 2V78)",
	},
	"SAE_5": {
		ID:          "SAE_5",
		Standard:    "SAE",
		PilotDiaMM:  314.32,
		PCDMM:       333.38,
		HolesCount:  8,
		HoleDiaMM:   11.0,
		Thread:      "M10",
		Description: "Колокол маховика компактных промышленных двигателей",
	},
	"GOST_NSH_32": {
		ID:          "GOST_NSH_32",
		Standard:    "GOST_NSH",
		PilotDiaMM:  68.0,
		PCDMM:       100.0,
		HolesCount:  4,
		HoleDiaMM:   13.0,
		Thread:      "M12",
		Description: "Посадочный фланец гидронасосов НШ-32 и НШ-50 правого/левого вращения",
	},
	"GOST_NSH_10": {
		ID:          "GOST_NSH_10",
		Standard:    "GOST_NSH",
		PilotDiaMM:  50.0,
		PCDMM:       75.0,
		HolesCount:  4,
		HoleDiaMM:   11.0,
		Thread:      "M10",
		Description: "Фланец компактного гидронасоса НШ-10 (рулевое управление / вспомогательная гидролиния)",
	},
	"LIFAN_2V78_CRANK": {
		ID:          "LIFAN_2V78_CRANK",
		Standard:    "SMALL_GAS_ENGINE",
		PilotDiaMM:  146.0,
		PCDMM:       165.1,
		HolesCount:  4,
		HoleDiaMM:   11.0,
		Thread:      "M10",
		Description: "Картерный фланец двухцилиндровых бензиновых двигателей Lifan/Loncin 24-30 л.с.",
	},
}

// Базовая библиотека валов
var ShaftStandards = map[string]ShaftInterface{
	"SPLINE_13T": {
		ID:          "SPLINE_13T",
		Type:        "spline",
		OuterDiaMM:  22.2,
		Splines:     13,
		Description: "Эвольвентный шлицевой вал насосов Parker, Danfoss, НШ-32У",
	},
	"SPLINE_6T": {
		ID:          "SPLINE_6T",
		Type:        "spline",
		OuterDiaMM:  25.0,
		Splines:     6,
		Description: "Прямобочный шлицевой вал тракторного стандарта ВОМ / НШ-32/50 советского стандарта",
	},
	"KEYED_25MM": {
		ID:          "KEYED_25MM",
		Type:        "keyed",
		OuterDiaMM:  25.4, // 1 дюйм или 25 мм
		Splines:     0,
		KeyWidthMM:  6.35, // 1/4"
		Description: "Цилиндрический вал со шпонкой бензиновых двигателей 13-24 л.с. (Lifan, Honda GX390)",
	},
}

// HandleFlangesCatalog отдаёт перечень стандартизированных интерфейсов
func (app *AppState) HandleFlangesCatalog(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	var flanges []MechanicalFlange
	for _, f := range FlangeStandards {
		flanges = append(flanges, f)
	}
	var shafts []ShaftInterface
	for _, s := range ShaftStandards {
		shafts = append(shafts, s)
	}

	json.NewEncoder(w).Encode(map[string]interface{}{
		"system":  "Национальный реестр стандартизованных интерфейсов (Port Registry)",
		"flanges": flanges,
		"shafts":  shafts,
	})
}
