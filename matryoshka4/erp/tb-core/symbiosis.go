// symbiosis.go — Промышленный и экологический симбиоз (по опыту Kalundborg, Дания и Sfridoo, Италия)
// Отходы и побочные продукты одного цеха становятся ресурсом для другого:
// - Отработанное масло -> отопление цеха и сушильной камеры
// - Стружка и обрезки стали -> кузнечный горн / металлопрокат
// - Медный провод со сгоревших обмоток -> вторичный электротехнический фонд
// - Чугунный лом -> плавильня отливок адаптеров

package main

import (
	"encoding/json"
	"net/http"
	"sync"
	"time"
)

// ByproductType — тип побочного ресурса
type ByproductType string

const (
	ByproductUsedOil   ByproductType = "USED_OIL_L"     // Отработанное масло (литры)
	ByproductScrapIron ByproductType = "SCRAP_STEEL_KG" // Лом и стружка черных металлов (кг)
	ByproductCopper    ByproductType = "COPPER_KG"      // Медь (кг)
	ByproductCastIron  ByproductType = "CAST_IRON_KG"   // Чугунные отливки (кг)
	ByproductWasteHeat ByproductType = "WASTE_HEAT_KWH" // Утилизируемое тепло от испытаний ДВС (кВт·ч)
)

// ByproductRecord — фиксация образовавшегося вторичного ресурса
type ByproductRecord struct {
	ID          string        `json:"id"`
	SourcePart  string        `json:"source_part_id"` // из какого узла получено
	Type        ByproductType `json:"type"`
	Amount      float64       `json:"amount"`
	Unit        string        `json:"unit"`
	Destination string        `json:"destination"` // Кузница, Печь отопления цеха, Рециклинг меди
	LoggedAt    time.Time     `json:"logged_at"`
}

// SymbiosisRegistry — балансовый регистр циркулярной экономики
type SymbiosisRegistry struct {
	mu      sync.RWMutex
	Totals  map[ByproductType]float64
	Records []ByproductRecord
}

var GlobalSymbiosis = &SymbiosisRegistry{
	Totals: map[ByproductType]float64{
		ByproductUsedOil:   120.0, // л
		ByproductScrapIron: 450.0, // кг
		ByproductCopper:    18.5,  // кг
		ByproductCastIron:  210.0, // кг
		ByproductWasteHeat: 85.0,  // кВт*ч
	},
}

// LogByproduct фиксирует появление побочного потока
func (sr *SymbiosisRegistry) LogByproduct(partID string, bType ByproductType, amount float64, dest string) ByproductRecord {
	sr.mu.Lock()
	defer sr.mu.Unlock()

	rec := ByproductRecord{
		ID:          time.Now().Format("symb-20060102-150405"),
		SourcePart:  partID,
		Type:        bType,
		Amount:      amount,
		Destination: dest,
		LoggedAt:    time.Now().UTC(),
	}
	sr.Totals[bType] += amount
	sr.Records = append(sr.Records, rec)
	return rec
}

// HandleSymbiosisFlows API
func (app *AppState) HandleSymbiosisFlows(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Content-Type", "application/json")
	GlobalSymbiosis.mu.RLock()
	defer GlobalSymbiosis.mu.RUnlock()

	json.NewEncoder(w).Encode(map[string]interface{}{
		"system":      "Kalundborg Industrial Symbiosis & Circular Economy",
		"description": "Баланс вторичных материальных и энергетических потоков цеха",
		"totals":      GlobalSymbiosis.Totals,
		"records_cnt": len(GlobalSymbiosis.Records),
	})
}
