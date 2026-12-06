package main

import (
	"crypto/ed25519"
	"sync"
	"time"
)

// ConditionType определяет состояние узла
type ConditionType string

const (
	ConditionNew   ConditionType = "NEW"
	ConditionReman ConditionType = "REMAN"
	ConditionUsed  ConditionType = "USED"
	ConditionScrap ConditionType = "SCRAP"
)

// RemanStatus определяет готовность к сборке
type RemanStatus string

const (
	RemanReady       RemanStatus = "READY"
	RemanInspection  RemanStatus = "NEEDS_INSPECTION"
	RemanUnderRepair RemanStatus = "UNDER_REPAIR"
	RemanDiscard     RemanStatus = "DISCARD"
)

// CatenaPartPassport цифровой паспорт узла/детали (Catena-X совместимый)
type CatenaPartPassport struct {
	ID               string            `json:"id"`
	CatenaID         string            `json:"catena_id"`
	Name             string            `json:"name"`
	Category         string            `json:"category"` // engine, hydraulics, chassis, axle, hitch, etc.
	Condition        ConditionType     `json:"condition"`
	RemanStatus      RemanStatus       `json:"reman_status"`
	ConditionPercent float64           `json:"condition_percent"` // 0..100
	RemanTimeHours   float64           `json:"reman_time_hours"`  // часы на восстановление
	DistanceKm       float64           `json:"distance_km"`       // логистическое плечо до цеха
	Location         string            `json:"location"`          // двор/гараж/цех/координаты
	TransferTerms    string            `json:"transfer_terms"`    // дар, бартер, выкуп, пай
	Interfaces       map[string]string `json:"interfaces"`        // фланцы, шлицы, посадка, давление
	Photos           []string          `json:"photos"`
	OwnerNodeID      string            `json:"owner_node_id"`
	AllocatedToPlan  string            `json:"allocated_to_plan,omitempty"`
	CreatedAt        time.Time         `json:"created_at"`
	UpdatedAt        time.Time         `json:"updated_at"`
}

// SlotRequirement требуемый функциональный слот в сборке техники
type SlotRequirement struct {
	SlotID          string            `json:"slot_id"`
	Category        string            `json:"category"`
	MinPowerHP      float64           `json:"min_power_hp,omitempty"`
	MinPressureBar  float64           `json:"min_pressure_bar,omitempty"`
	InterfaceFilter map[string]string `json:"interface_filter,omitempty"`
}

// CompatibilityResult результат матчинга узла к слоту
type CompatibilityResult struct {
	Compatible bool    `json:"compatible"`
	Type       string  `json:"type"` // DIRECT, ADAPTER, INCOMPATIBLE
	AdapterReq string  `json:"adapter_req,omitempty"`
	TrustScore float64 `json:"trust_score"` // 0.0 .. 1.0
}

// OFacTCandidate кандидат на слот по алгоритму OFacT
type OFacTCandidate struct {
	Passport      CatenaPartPassport  `json:"passport"`
	Compatibility CompatibilityResult `json:"compatibility"`
	OFacTScore    float64             `json:"ofact_score"` // Score = C% / (D_km + T_reman)
}

// AssemblyPlan сборочный план техники (например, GVCS LifeTrac)
type AssemblyPlan struct {
	PlanID       string                    `json:"plan_id"`
	TargetModel  string                    `json:"target_model"`
	Status       string                    `json:"status"` // DRAFT, ALLOCATED, IN_PROGRESS, COMPLETED
	Slots        map[string]OFacTCandidate `json:"slots"`
	DeficitSlots []string                  `json:"deficit_slots"`
	TotalScore   float64                   `json:"total_score"`
	TotalRemanH  float64                   `json:"total_reman_hours"`
	CreatedAt    time.Time                 `json:"created_at"`
}

// MemberAccount аккаунт участника кооператива (Timebank + LETS + паи)
type MemberAccount struct {
	MemberID    string  `json:"member_id"`
	Name        string  `json:"name"`
	NodeID      string  `json:"node_id"`
	LETSBalance float64 `json:"lets_balance"` // взаимозачет; сумма по всей сети = 0
	TimebankH   float64 `json:"timebank_hours"`
	KarmaPoints float64 `json:"karma_points"`
	SharesCount int     `json:"shares_count"`
}

// LETSTransaction запись взаимозачета LETS
type LETSTransaction struct {
	TxID      string    `json:"tx_id"`
	SenderID  string    `json:"sender_id"`
	RecvID    string    `json:"recv_id"`
	Amount    float64   `json:"amount"`
	Reason    string    `json:"reason"`
	Timestamp time.Time `json:"timestamp"`
}

// TractorReservation бронирование техники с отчислением в фонд ремонта
type TractorReservation struct {
	ReservationID string    `json:"reservation_id"`
	MemberID      string    `json:"member_id"`
	TractorID     string    `json:"tractor_id"`
	HoursBooked   float64   `json:"hours_booked"`
	RepairFundDed float64   `json:"repair_fund_deducted"` // 0.2 ч / 1.0 ч
	Status        string    `json:"status"`
	CreatedAt     time.Time `json:"created_at"`
}

// OpLogEntry операция в распределённом журнале для федерации и USB-синка
type OpLogEntry struct {
	ID        string    `json:"id"`
	NodeID    string    `json:"node_id"`
	Lamport   uint64    `json:"lamport"`
	Timestamp time.Time `json:"timestamp"`
	OpType    string    `json:"op_type"` // PASSPORT_PUT, LETS_TX, WORK_LOG, RESERVATION
	Payload   string    `json:"payload"` // JSON строка
	Signature string    `json:"signature"`
}

// NodeIdentity идентификатор узла
type NodeIdentity struct {
	NodeID     string              `json:"node_id"`
	Name       string              `json:"name"`
	Role       string              `json:"role"` // цех, склад, двор, штаб
	PublicKey  string              `json:"public_key"`
	PrivateKey ed25519.PrivateKey `json:"-"`
	TrustLevel string              `json:"trust_level"`
}

// AppState общее хранилище в памяти для tb-core
type AppState struct {
	mu           sync.RWMutex
	Node         NodeIdentity
	LamportClock uint64

	Passports    map[string]CatenaPartPassport
	Members      map[string]*MemberAccount
	LETSTxLog    []LETSTransaction
	Reservations map[string]TractorReservation
	RepairFundH  float64
	Plans        map[string]AssemblyPlan
	OpLog        []OpLogEntry
	Peers        map[string]NodeIdentity
}
