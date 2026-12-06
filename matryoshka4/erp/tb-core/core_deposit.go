// core_deposit.go — Обменная программа узлов Cat Reman (Core Deposit System)
// Обеспечивает непрерывный приток б/у агрегатов для восстановления (Remanufacturing)
// и предотвращает их выбрасывание в металлолом.

package main

import (
	"encoding/json"
	"fmt"
	"net/http"
	"time"
)

// CoreExchangeStatus — жизненный цикл обменного фонда (Core)
type CoreExchangeStatus string

const (
	CoreExpected      CoreExchangeStatus = "CORE_EXPECTED"      // узел выдан, возврат старого ожидается
	CoreReceived      CoreExchangeStatus = "CORE_RECEIVED"      // старый узел сдан, депозит возвращен
	CoreRemanQueued   CoreExchangeStatus = "CORE_REMAN_QUEUED"   // узел принят на дефектовку в Reman-цех
	CoreScrapped      CoreExchangeStatus = "CORE_SCRAPPED"      // непригоден, утилизирован в симбиоз
)

// CoreExchangeRecord — запись в обменном реестре Cat Reman
type CoreExchangeRecord struct {
	ID             string             `json:"id"`
	MemberID       string             `json:"member_id"`
	IssuedPartID   string             `json:"issued_part_id"`   // выданный восстановленный узел
	DepositLETS    float64            `json:"deposit_lets"`     // залоговая сумма в LETS (заморожена)
	Status         CoreExchangeStatus `json:"status"`
	ReturnedPartID string             `json:"returned_part_id"` // сданный старый узел (Core)
	IssuedAt       time.Time          `json:"issued_at"`
	ReturnedAt     *time.Time         `json:"returned_at,omitempty"`
}

// IssueWithCoreDeposit оформляет выдачу агрегата с удержанием залога за возврат старого узла
func (app *AppState) IssueWithCoreDeposit(memberID, partID string, depositLETS float64) (*CoreExchangeRecord, error) {
	app.mu.Lock()
	defer app.mu.Unlock()

	mem, ok := app.Members[memberID]
	if !ok {
		return nil, fmt.Errorf("участник %s не найден", memberID)
	}

	// Списываем депозит (может уходить в минус в рамках кредитного лимита LETS)
	mem.LETSBalance -= depositLETS

	rec := &CoreExchangeRecord{
		ID:           fmt.Sprintf("core-%d", time.Now().UnixNano()),
		MemberID:     memberID,
		IssuedPartID: partID,
		DepositLETS:  depositLETS,
		Status:       CoreExpected,
		IssuedAt:     time.Now().UTC(),
	}

	app.recordOpLogLocked("CORE_DEPOSIT_ISSUED", fmt.Sprintf("Участнику %s выдан узел %s с депозитом %f LETS", memberID, partID, depositLETS))
	return rec, nil
}

// ReturnCore принимаем старый узел, размораживаем залог и начисляем карму за замкнутый цикл
func (app *AppState) ReturnCore(record *CoreExchangeRecord, returnedPart CatenaPartPassport) error {
	app.mu.Lock()
	defer app.mu.Unlock()

	mem, ok := app.Members[record.MemberID]
	if !ok {
		return fmt.Errorf("участник не найден")
	}

	// Возврат залога
	mem.LETSBalance += record.DepositLETS
	// Бонус кармы за участие в циркулярном обороте
	mem.KarmaPoints += 15.0

	// Регистрируем сданный Core в каталоге Catena-X со статусом NEEDS_INSPECTION
	returnedPart.RemanStatus = RemanInspection
	returnedPart.Condition = ConditionUsed
	app.Passports[returnedPart.ID] = returnedPart

	record.Status = CoreReceived
	now := time.Now().UTC()
	record.ReturnedAt = &now
	record.ReturnedPartID = returnedPart.ID

	app.recordOpLogLocked("CORE_DEPOSIT_RETURNED", fmt.Sprintf("Принят узел Core %s от %s, депозит %f LETS разморожен", returnedPart.ID, record.MemberID, record.DepositLETS))
	return nil
}

// HandleCoreExchange API
func (app *AppState) HandleCoreExchange(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(map[string]interface{}{
		"system":      "Cat Reman Core Deposit Exchange",
		"description": "Обменная программа узлов: сдай старый агрегат — верни залог и направь металл в новый жизненный цикл.",
		"policy":      "Возврат залога 100% при сдаче комплектного изношенного узла без трещин корпуса.",
	})
}
