package main

import (
	"encoding/json"
	"fmt"
	"math"
	"net/http"
	"time"
)

// HandleCoopBalances возвращает балансы всех участников и подтверждает инвариант суммы LETS = 0
func (app *AppState) HandleCoopBalances(w http.ResponseWriter, r *http.Request) {
	app.mu.RLock()
	defer app.mu.RUnlock()

	totalLETS := 0.0
	members := make([]MemberAccount, 0, len(app.Members))
	for _, m := range app.Members {
		members = append(members, *m)
		totalLETS += m.LETSBalance
	}

	// Округление для проверки плавающей точки
	isZeroSum := math.Abs(totalLETS) < 1e-6

	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	json.NewEncoder(w).Encode(map[string]interface{}{
		"members_count":   len(members),
		"members":         members,
		"repair_fund_h":   app.RepairFundH,
		"total_lets_sum":  math.Round(totalLETS*100) / 100,
		"is_zero_sum":     isZeroSum,
		"invariant_check": "КОН LETS: сумма взаимных обязательств замкнутой сети строго равна 0",
	})
}

// HandleCoopTransfer выполняет взаимный расчёт LETS (списано со счета A, начислено на счет B)
func (app *AppState) HandleCoopTransfer(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}

	var req struct {
		SenderID string  `json:"sender_id"`
		RecvID   string  `json:"recv_id"`
		Amount   float64 `json:"amount"`
		Reason   string  `json:"reason"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		http.Error(w, "Invalid JSON: "+err.Error(), http.StatusBadRequest)
		return
	}

	if req.SenderID == "" || req.RecvID == "" || req.Amount <= 0 {
		http.Error(w, "Invalid transfer parameters (amount must be > 0)", http.StatusBadRequest)
		return
	}

	app.mu.Lock()
	defer app.mu.Unlock()

	sender, ok1 := app.Members[req.SenderID]
	recv, ok2 := app.Members[req.RecvID]
	if !ok1 || !ok2 {
		http.Error(w, "Sender or Receiver not found", http.StatusNotFound)
		return
	}

	sender.LETSBalance -= req.Amount
	recv.LETSBalance += req.Amount

	tx := LETSTransaction{
		TxID:      fmt.Sprintf("tx-%d", time.Now().UnixNano()),
		SenderID:  req.SenderID,
		RecvID:    req.RecvID,
		Amount:    req.Amount,
		Reason:    req.Reason,
		Timestamp: time.Now().UTC(),
	}
	app.LETSTxLog = append(app.LETSTxLog, tx)

	payloadBytes, _ := json.Marshal(tx)
	app.recordOpLogLocked("LETS_TX", string(payloadBytes))

	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	json.NewEncoder(w).Encode(map[string]interface{}{
		"status":      "success",
		"transaction": tx,
		"sender":      sender,
		"receiver":    recv,
	})
}

// HandleCoopWorkLog регистрирует отработанные часы в Timebank и начисляет карму
func (app *AppState) HandleCoopWorkLog(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}

	var req struct {
		MemberID string  `json:"member_id"`
		Hours    float64 `json:"hours"`
		Activity string  `json:"activity"` // reman, assembly, delivery, donation
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		http.Error(w, "Invalid JSON: "+err.Error(), http.StatusBadRequest)
		return
	}

	app.mu.Lock()
	defer app.mu.Unlock()

	member, ok := app.Members[req.MemberID]
	if !ok {
		http.Error(w, "Member not found", http.StatusNotFound)
		return
	}

	member.TimebankH += req.Hours
	// Карма дарителя/мастера: за каждый час работы +1 карма, за дар узла +5
	karmaGain := req.Hours * 1.0
	if req.Activity == "donation" {
		karmaGain += 5.0
	}
	member.KarmaPoints += karmaGain

	payloadBytes, _ := json.Marshal(map[string]interface{}{
		"member_id": req.MemberID,
		"hours":     req.Hours,
		"activity":  req.Activity,
	})
	app.recordOpLogLocked("WORK_LOG", string(payloadBytes))

	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	json.NewEncoder(w).Encode(map[string]interface{}{
		"status":     "success",
		"member":     member,
		"karma_gain": karmaGain,
	})
}

// HandleTractorBooking бронирует технику и удерживает 0.2 ч/час в фонд ремонта техники
func (app *AppState) HandleTractorBooking(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}

	var req struct {
		MemberID  string  `json:"member_id"`
		TractorID string  `json:"tractor_id"`
		Hours     float64 `json:"hours"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		http.Error(w, "Invalid JSON: "+err.Error(), http.StatusBadRequest)
		return
	}

	if req.Hours <= 0 {
		http.Error(w, "Hours must be > 0", http.StatusBadRequest)
		return
	}

	app.mu.Lock()
	defer app.mu.Unlock()

	member, ok := app.Members[req.MemberID]
	if !ok {
		http.Error(w, "Member not found", http.StatusNotFound)
		return
	}

	// Списание трудочасов: полное время использования
	totalCost := req.Hours
	if member.TimebankH < totalCost {
		http.Error(w, fmt.Sprintf("Insufficient Timebank balance: have %.2f h, need %.2f h", member.TimebankH, totalCost), http.StatusBadRequest)
		return
	}

	member.TimebankH -= totalCost

	// Автоматическое отчисление в фонд ремонта: 0.2 ч за каждый отработанный час
	repairContribution := req.Hours * 0.2
	app.RepairFundH += repairContribution

	res := TractorReservation{
		ReservationID: fmt.Sprintf("res-%d", time.Now().UnixNano()),
		MemberID:      req.MemberID,
		TractorID:     req.TractorID,
		HoursBooked:   req.Hours,
		RepairFundDed: repairContribution,
		Status:        "CONFIRMED",
		CreatedAt:     time.Now().UTC(),
	}
	app.Reservations[res.ReservationID] = res

	payloadBytes, _ := json.Marshal(res)
	app.recordOpLogLocked("RESERVATION", string(payloadBytes))

	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	json.NewEncoder(w).Encode(map[string]interface{}{
		"status":        "confirmed",
		"reservation":   res,
		"repair_fund_h": app.RepairFundH,
		"member":        member,
	})
}
