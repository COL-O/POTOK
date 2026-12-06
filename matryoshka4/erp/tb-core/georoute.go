// georoute.go — Обратная логистика и путевой лист манипулятора
// Вычисляет фактическое логистическое плечо D_km по формуле Haversine
// и формирует маршрутный лист объезда дворов для забора тяжелых агрегатов.

package main

import (
	"encoding/json"
	"fmt"
	"math"
	"net/http"
	"strconv"
	"strings"
)

// GeoPoint — географическая координата
type GeoPoint struct {
	Lat float64 `json:"lat"`
	Lon float64 `json:"lon"`
}

// WorkshopBase — координаты базового цеха сборки (по умолчанию Воронежский цех)
var WorkshopBase = GeoPoint{Lat: 51.6720, Lon: 39.1840}

// HaversineKm вычисляет расстояние по дуге большого круга между двумя координатами
func HaversineKm(p1, p2 GeoPoint) float64 {
	const earthRadiusKm = 6371.0

	dLat := (p2.Lat - p1.Lat) * (math.Pi / 180.0)
	dLon := (p2.Lon - p1.Lon) * (math.Pi / 180.0)

	lat1 := p1.Lat * (math.Pi / 180.0)
	lat2 := p2.Lat * (math.Pi / 180.0)

	a := math.Sin(dLat/2)*math.Sin(dLat/2) +
		math.Sin(dLon/2)*math.Sin(dLon/2)*math.Cos(lat1)*math.Cos(lat2)
	c := 2 * math.Atan2(math.Sqrt(a), math.Sqrt(1-a))

	return math.Round((earthRadiusKm*c)*10) / 10
}

// ParseGeoPoint парсит строку координат из ODK / Catena-X ("51.672 39.184" или "51.672,39.184")
func ParseGeoPoint(raw string) (GeoPoint, bool) {
	raw = strings.ReplaceAll(raw, ",", " ")
	parts := strings.Fields(raw)
	if len(parts) < 2 {
		return GeoPoint{}, false
	}
	lat, err1 := strconv.ParseFloat(parts[0], 64)
	lon, err2 := strconv.ParseFloat(parts[1], 64)
	if err1 != nil || err2 != nil {
		return GeoPoint{}, false
	}
	return GeoPoint{Lat: lat, Lon: lon}, true
}

// ManipulatorStop — точка маршрута для забора узла
type ManipulatorStop struct {
	StopNumber int      `json:"stop_number"`
	PassportID string   `json:"passport_id"`
	PartName   string   `json:"part_name"`
	Category   string   `json:"category"`
	Location   string   `json:"location"`
	Coords     GeoPoint `json:"coords"`
	DistanceKm float64  `json:"distance_from_base_km"`
	EstWeightKg float64 `json:"estimated_weight_kg"`
}

// HandleManipulatorRoute формирует путевой лист манипулятора
func (app *AppState) HandleManipulatorRoute(w http.ResponseWriter, r *http.Request) {
	app.mu.RLock()
	defer app.mu.RUnlock()

	var stops []ManipulatorStop
	stopNum := 1
	totalWeight := 0.0
	maxDistance := 0.0

	for _, p := range app.Passports {
		// Забираем узлы, находящиеся во дворах или на удаленных складах
		if p.Location != "Цех-Главный" && p.Location != "" {
			var pt GeoPoint
			if gpsStr, ok := p.Interfaces["gps"]; ok {
				if parsed, ok := ParseGeoPoint(gpsStr); ok {
					pt = parsed
				}
			}
			if pt.Lat == 0 && pt.Lon == 0 {
				// Условная точка при отсутствии GPS
				pt = GeoPoint{Lat: WorkshopBase.Lat + 0.05*float64(stopNum), Lon: WorkshopBase.Lon + 0.03*float64(stopNum)}
			}

			dist := HaversineKm(WorkshopBase, pt)
			if dist > maxDistance {
				maxDistance = dist
			}

			// Оценка веса узла
			weight := 80.0
			if p.Category == "engine" {
				weight = 120.0
			} else if p.Category == "axle" {
				weight = 180.0
			} else if p.Category == "hydraulics" {
				weight = 45.0
			}
			totalWeight += weight

			stops = append(stops, ManipulatorStop{
				StopNumber:  stopNum,
				PassportID:  p.ID,
				PartName:    p.Name,
				Category:    p.Category,
				Location:    p.Location,
				Coords:      pt,
				DistanceKm:  dist,
				EstWeightKg: weight,
			})
			stopNum++
		}
	}

	if r.URL.Query().Get("format") == "html" {
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		fmt.Fprintf(w, `<!DOCTYPE html><html><head><meta charset="utf-8"><title>Путевой лист манипулятора</title>
		<style>body{font-family:sans-serif;padding:24px;line-height:1.5;} table{width:100%%;border-collapse:collapse;margin-top:16px;} th,td{border:1px solid #ccc;padding:8px 12px;text-align:left;} th{background:#eee;} .badge{background:#e0f2fe;padding:2px 6px;border-radius:4px;}</style></head>
		<body>
		<h2>РЕЙСОВЫЙ ПУТЕВОЙ ЛИСТ КРАНА-МАНИПУЛЯТОРА</h2>
		<p><b>База:</b> Цех Варанаси (%f, %f) | <b>Точек сбора:</b> %d | <b>Общий тоннаж:</b> %.1f кг | <b>Макс. плечо:</b> %.1f км</p>
		<table>
		<thead><tr><th>№</th><th>Код узла</th><th>Наименование</th><th>Адрес / Двор</th><th>Плечо (км)</th><th>Вес (кг)</th><th>Отметка водителя</th></tr></thead><tbody>`,
			WorkshopBase.Lat, WorkshopBase.Lon, len(stops), totalWeight, maxDistance)

		for _, s := range stops {
			fmt.Fprintf(w, "<tr><td>%d</td><td><code>%s</code></td><td>%s</td><td>%s</td><td>%.1f км</td><td>%.0f кг</td><td>[  ] Загружено</td></tr>",
				s.StopNumber, s.PassportID, s.PartName, s.Location, s.DistanceKm, s.EstWeightKg)
		}
		fmt.Fprint(w, `</tbody></table>
		<p style="margin-top:30px;">Водитель-оператор: _________________ / _________________ / Подпись: _______</p>
		</body></html>`)
		return
	}

	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(map[string]interface{}{
		"base_coords":       WorkshopBase,
		"stops_count":       len(stops),
		"total_weight_kg":   totalWeight,
		"max_radius_km":     maxDistance,
		"stops":             stops,
		"logistics_policy":  "Reverse Logistics // OSE & Circular Supply Chain",
	})
}
