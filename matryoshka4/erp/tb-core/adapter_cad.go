// adapter_cad.go — Параметрический генератор чертежей переходных плит (SVG и DXF для ЧПУ-плазмореза)
// Автоматически строит переходную плиту между фланцем ДВС и фланцем гидронасоса,
// разводя отверстия крепежа по углам для исключения коллизий болтов.

package main

import (
	"fmt"
	"math"
	"net/http"
)

// GenerateAdapterSVG генерирует векторный SVG-чертёж переходной плиты для браузера/смартфона
func GenerateAdapterSVG(fEng, fPump MechanicalFlange) string {
	plateDia := math.Max(fEng.PCDMM, fPump.PCDMM) + 40.0
	center := plateDia / 2.0
	pilotPumpR := fPump.PilotDiaMM / 2.0

	svg := fmt.Sprintf(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %.1f %.1f" width="400" height="400" style="background:#0f172a; border-radius:8px;">
		<!-- Внешний контур плиты -->
		<circle cx="%.1f" cy="%.1f" r="%.1f" fill="none" stroke="#38bdf8" stroke-width="2"/>
		
		<!-- Центральное посадочное отверстие под буртик насоса -->
		<circle cx="%.1f" cy="%.1f" r="%.1f" fill="#1e293b" stroke="#f59e0b" stroke-width="2" stroke-dasharray="4"/>
		<text x="%.1f" y="%.1f" fill="#f59e0b" font-size="10" text-anchor="middle" font-family="sans-serif">Посадка d=%.1f мм</text>
		
		<!-- Окружность центров ДВС (PCD 1) -->
		<circle cx="%.1f" cy="%.1f" r="%.1f" fill="none" stroke="#64748b" stroke-width="1" stroke-dasharray="2"/>
		
		<!-- Окружность центров Насоса (PCD 2) -->
		<circle cx="%.1f" cy="%.1f" r="%.1f" fill="none" stroke="#64748b" stroke-width="1" stroke-dasharray="2"/>
	`, plateDia, plateDia, center, center, center-2, center, center, pilotPumpR, center, center+4, fPump.PilotDiaMM,
		center, center, fEng.PCDMM/2.0, center, center, fPump.PCDMM/2.0)

	// Отверстия под ДВС (PCD 1)
	step1 := (2.0 * math.Pi) / float64(fEng.HolesCount)
	for i := 0; i < fEng.HolesCount; i++ {
		angle := float64(i) * step1
		x := center + (fEng.PCDMM/2.0)*math.Cos(angle)
		y := center + (fEng.PCDMM/2.0)*math.Sin(angle)
		svg += fmt.Sprintf(`<circle cx="%.1f" cy="%.1f" r="%.1f" fill="#ef4444" stroke="#fff" stroke-width="1"/>`,
			x, y, fEng.HoleDiaMM/2.0)
	}

	// Отверстия под гидронасос (PCD 2), повернутые на 45 градусов во избежание коллизий
	offsetAngle := math.Pi / 4.0
	step2 := (2.0 * math.Pi) / float64(fPump.HolesCount)
	for i := 0; i < fPump.HolesCount; i++ {
		angle := float64(i)*step2 + offsetAngle
		x := center + (fPump.PCDMM/2.0)*math.Cos(angle)
		y := center + (fPump.PCDMM/2.0)*math.Sin(angle)
		svg += fmt.Sprintf(`<circle cx="%.1f" cy="%.1f" r="%.1f" fill="#22c55e" stroke="#fff" stroke-width="1"/>`,
			x, y, fPump.HoleDiaMM/2.0)
	}

	// Поясняющие подписи
	svg += fmt.Sprintf(`
		<text x="12" y="24" fill="#38bdf8" font-size="12" font-weight="bold" font-family="sans-serif">АДАПТЕР: %s &harr; %s</text>
		<text x="12" y="42" fill="#ef4444" font-size="10" font-family="sans-serif">&bull; Крепёж ДВС: %d отв. d=%.0f на PCD=%.0f</text>
		<text x="12" y="58" fill="#22c55e" font-size="10" font-family="sans-serif">&bull; Крепёж Насоса: %d отв. d=%.0f на PCD=%.0f (сдвиг 45&deg;)</text>
		<text x="12" y="%.1f" fill="#94a3b8" font-size="10" font-family="sans-serif">Толщина плиты: 12 мм (Сталь 20 / Ст3сп)</text>
	</svg>`, fEng.ID, fPump.ID, fEng.HolesCount, fEng.HoleDiaMM, fEng.PCDMM, fPump.HolesCount, fPump.HoleDiaMM, fPump.PCDMM, plateDia-10)

	return svg
}

// GenerateAdapterDXF генерирует стандартный ASCII DXF (AutoCAD R12) для станка плазменного раскроя (ЧПУ)
func GenerateAdapterDXF(fEng, fPump MechanicalFlange) string {
	plateRadius := (math.Max(fEng.PCDMM, fPump.PCDMM) + 40.0) / 2.0

	dxf := "0\nSECTION\n2\nENTITIES\n"

	// 1. Внешний круг плиты (слой CUT_OUTER)
	dxf += fmt.Sprintf("0\nCIRCLE\n8\nCUT_OUTER\n10\n0.0\n20\n0.0\n30\n0.0\n40\n%.3f\n", plateRadius)

	// 2. Центральное отверстие насоса (слой CUT_HOLES)
	dxf += fmt.Sprintf("0\nCIRCLE\n8\nCUT_HOLES\n10\n0.0\n20\n0.0\n30\n0.0\n40\n%.3f\n", fPump.PilotDiaMM/2.0)

	// 3. Отверстия фланца ДВС (слой CUT_HOLES)
	step1 := (2.0 * math.Pi) / float64(fEng.HolesCount)
	for i := 0; i < fEng.HolesCount; i++ {
		angle := float64(i) * step1
		x := (fEng.PCDMM / 2.0) * math.Cos(angle)
		y := (fEng.PCDMM / 2.0) * math.Sin(angle)
		dxf += fmt.Sprintf("0\nCIRCLE\n8\nCUT_HOLES\n10\n%.3f\n20\n%.3f\n30\n0.0\n40\n%.3f\n", x, y, fEng.HoleDiaMM/2.0)
	}

	// 4. Отверстия фланца гидронасоса (слой CUT_HOLES, со сдвигом 45 градусов)
	offsetAngle := math.Pi / 4.0
	step2 := (2.0 * math.Pi) / float64(fPump.HolesCount)
	for i := 0; i < fPump.HolesCount; i++ {
		angle := float64(i)*step2 + offsetAngle
		x := (fPump.PCDMM / 2.0) * math.Cos(angle)
		y := (fPump.PCDMM / 2.0) * math.Sin(angle)
		dxf += fmt.Sprintf("0\nCIRCLE\n8\nCUT_HOLES\n10\n%.3f\n20\n%.3f\n30\n0.0\n40\n%.3f\n", x, y, fPump.HoleDiaMM/2.0)
	}

	dxf += "0\nENDSEC\n0\nEOF\n"
	return dxf
}

// HandleAdapterCAD API эндпоинт генерации чертежа адаптера
func (app *AppState) HandleAdapterCAD(w http.ResponseWriter, r *http.Request) {
	engID := r.URL.Query().Get("engine")
	pumpID := r.URL.Query().Get("pump")
	format := r.URL.Query().Get("format")

	if engID == "" {
		engID = "LIFAN_2V78_CRANK"
	}
	if pumpID == "" {
		pumpID = "GOST_NSH_32"
	}

	fEng, ok1 := FlangeStandards[engID]
	fPump, ok2 := FlangeStandards[pumpID]

	if !ok1 || !ok2 {
		http.Error(w, "Неизвестный тип фланца. Доступные: LIFAN_2V78_CRANK, SAE_4, GOST_NSH_32, GOST_NSH_10", http.StatusBadRequest)
		return
	}

	if format == "dxf" {
		w.Header().Set("Content-Type", "application/dxf")
		w.Header().Set("Content-Disposition", fmt.Sprintf("attachment; filename=\"adapter_%s_%s.dxf\"", engID, pumpID))
		w.Write([]byte(GenerateAdapterDXF(fEng, fPump)))
		return
	}

	// По умолчанию отдаём SVG
	w.Header().Set("Content-Type", "image/svg+xml; charset=utf-8")
	w.Write([]byte(GenerateAdapterSVG(fEng, fPump)))
}
