// Package main — store.go: Хранилище состояния IOTA-SDK с персистентностью.
// Обеспечивает автономную работу (встроенный JSON/KV файл) и сериализацию дельт.
package main

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"sync"
	"time"
)

type Store struct {
	mu           sync.RWMutex
	dataDir      string
	Users        map[string]*User                 `json:"users"`
	Products     map[string]*Product              `json:"products"`
	Movements    []StockMovement                  `json:"movements"`
	WorkOrders   map[string]*WorkOrder            `json:"work_orders"`
	Employees    map[string]*Employee             `json:"employees"`
	Shifts       []LaborShift                     `json:"shifts"`
	Accounts     map[string]*Account              `json:"accounts"`
	Transactions []FinancialTransaction           `json:"transactions"`
	NodeInfo     BuddingNodeInfo                  `json:"node_info"`
	PendingDeltas []BuddingDelta                  `json:"pending_deltas"`
	AppliedDeltas map[string]int64                `json:"applied_deltas"` // DeltaID -> Timestamp
}

func NewStore(dataDir string, mode BuddingMode, deviceName string, deviceType DeviceType) (*Store, error) {
	if err := os.MkdirAll(dataDir, 0755); err != nil {
		return nil, fmt.Errorf("failed to create dataDir %s: %w", dataDir, err)
	}

	nodeID := "iota-hub-0"
	if mode == BuddingModeEdge {
		nodeID = fmt.Sprintf("iota-edge-%s-%d", deviceName, time.Now().Unix()%10000)
	}

	s := &Store{
		dataDir:       dataDir,
		Users:         make(map[string]*User),
		Products:      make(map[string]*Product),
		Movements:     make([]StockMovement, 0),
		WorkOrders:    make(map[string]*WorkOrder),
		Employees:     make(map[string]*Employee),
		Shifts:        make([]LaborShift, 0),
		Accounts:      make(map[string]*Account),
		Transactions:  make([]FinancialTransaction, 0),
		NodeInfo: BuddingNodeInfo{
			NodeID:              nodeID,
			DeviceName:          deviceName,
			DeviceType:          deviceType,
			Mode:                mode,
			ParentHubURL:        "http://127.0.0.1:8081",
			IsAutonomous:        true,
			LocalColaNodePort:   9067,
			UnsyncedDeltasCount: 0,
			LastHubContact:      time.Now().Unix(),
		},
		PendingDeltas: make([]BuddingDelta, 0),
		AppliedDeltas: make(map[string]int64),
	}

	stateFile := filepath.Join(dataDir, "iota_state.json")
	if _, err := os.Stat(stateFile); err == nil {
		if err := s.load(stateFile); err == nil && len(s.Products) > 0 {
			return s, nil
		}
	}

	// Инициализация стартовой номенклатуры GVCS и артели
	s.seedInitialData()
	_ = s.save()
	return s, nil
}

func (s *Store) seedInitialData() {
	now := time.Now().Unix()

	// 1. Пользователи
	s.Users["admin"] = &User{
		ID:          "usr-01",
		Username:    "admin",
		FullName:    "Руководитель Артели",
		Role:        RoleAdmin,
		ColaAddress: "ERA34c0958603247678f6508693",
		CreatedAt:   now,
	}

	// 2. Номенклатура компонентов GVCS LifeTrac V1 & PowerCube V1
	s.Products["LT-FRM-01"] = &Product{
		ID:               "prod-01",
		SKU:              "LT-FRM-01",
		Name:             "Рама несущая LifeTrac V1 (сталь 09Г2С)",
		Category:         CatFrame,
		Description:      "Пространственная сварная рама мини-трактора LifeTrac v1",
		Unit:             "шт",
		DrawingDocHash:   "CX-HASH-CX-CHS-LT1-1796807454",
		DrawingColaBlock: 5,
		PriceCOOP:        125000.0,
		QuantityInStock:  2.0,
		MinStock:         1.0,
		CreatedAt:        now,
	}

	s.Products["LT-FLN-32"] = &Product{
		ID:               "prod-02",
		SKU:              "LT-FLN-32",
		Name:             "Фланец переходной гидромотора НШ-32",
		Category:         CatHydraulics,
		Description:      "Фланец точёный с центрирующей выточкой и крепёжными отверстиями М10 (DXF)",
		Unit:             "шт",
		DrawingDocHash:   "993aab704d2e8b15ca88b2014ac9f81a7b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e",
		DrawingColaBlock: 4,
		PriceCOOP:        3800.0,
		QuantityInStock:  8.0,
		MinStock:         4.0,
		CreatedAt:        now,
	}

	s.Products["LT-HYD-NSH32"] = &Product{
		ID:               "prod-03",
		SKU:              "LT-HYD-NSH32",
		Name:             "Гидромотор шестерённый НШ-32-3 левый",
		Category:         CatHydraulics,
		Description:      "Рабочий объём 32 см3, номинальное давление 160 бар",
		Unit:             "шт",
		DrawingDocHash:   "",
		PriceCOOP:        8500.0,
		QuantityInStock:  4.0,
		MinStock:         2.0,
		CreatedAt:        now,
	}

	s.Products["PC-BLOK-V1"] = &Product{
		ID:               "prod-04",
		SKU:              "PC-BLOK-V1",
		Name:             "Силовой агрегат PowerCube V1 (24 л.с. + НШ-32)",
		Category:         CatAssembly,
		Description:      "Автономный гидрофицированный энергомодуль GVCS",
		Unit:             "шт",
		DrawingDocHash:   "89c3566cb7112048cd3e449911eeaa2233445566778899aabbccddeeff001122",
		DrawingColaBlock: 3,
		PriceCOOP:        185000.0,
		QuantityInStock:  1.0,
		MinStock:         1.0,
		CreatedAt:        now,
	}

	// 3. Мастера артели
	s.Employees["emp-ivan"] = &Employee{
		ID:                  "emp-ivan",
		Name:                "Иван Кузнецов",
		SkillLevel:          6,
		Workshop:            "Механообрабатывающий цех (ЧПУ)",
		ColaAddress:         "ERA34c0958603247678f6508693",
		TotalLaborHours:     42.5,
		PendingColaTransfer: 0.0,
		ReputationScore:     95.0,
		CreatedAt:           now,
	}

	s.Employees["emp-alex"] = &Employee{
		ID:                  "emp-alex",
		Name:                "Алексей Смирнов",
		SkillLevel:          5,
		Workshop:            "Сварочно-сборочный участок",
		ColaAddress:         "ERA70446af6c4d8b6ce4177f469",
		TotalLaborHours:     38.0,
		PendingColaTransfer: 0.0,
		ReputationScore:     88.0,
		CreatedAt:           now,
	}

	// 4. Наряды на производство (OFacT)
	s.WorkOrders["WO-LT-01"] = &WorkOrder{
		ID:               "WO-LT-01",
		Title:            "Изготовление фланца крепления гидромотора НШ-32 (4 шт)",
		TargetMachine:    "LIFETRAC_V1",
		AssignedTo:       "emp-ivan",
		Status:           OrderStatusCompleted,
		RequiredHours:    4.0,
		ActualHours:      4.5,
		BOMItems: []OrderItem{
			{ProductID: "prod-02", SKU: "LT-FLN-32", Name: "Фланец переходной", RequiredQty: 4, AllocatedQty: 4},
		},
		ColaNotaryTxHash: "993aab704d2e8b15ca88b2014ac9f81a7b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e",
		ColaBlockHeight:  4,
		CatenaPassportID: "CX-FLN-32-01",
		TechMapURI:       "/guide/adapter_plate",
		CreatedAt:        now - 86400,
		CompletedAt:      now - 3600,
	}

	s.WorkOrders["WO-LT-02"] = &WorkOrder{
		ID:               "WO-LT-02",
		Title:            "Финальная сборка и опрессовка гидросистемы LifeTrac V1",
		TargetMachine:    "LIFETRAC_V1",
		AssignedTo:       "emp-alex",
		Status:           OrderStatusInProgress,
		RequiredHours:    8.0,
		ActualHours:      3.5,
		BOMItems: []OrderItem{
			{ProductID: "prod-01", SKU: "LT-FRM-01", Name: "Рама несущая", RequiredQty: 1, AllocatedQty: 1},
			{ProductID: "prod-03", SKU: "LT-HYD-NSH32", Name: "Гидромотор НШ-32", RequiredQty: 2, AllocatedQty: 2},
		},
		CatenaPassportID: "CX-CHS-LT1",
		CreatedAt:        now - 14400,
	}

	// 5. Финансовые счета
	s.Accounts["ACC-COOP-MAIN"] = &Account{
		ID:        "ACC-COOP-MAIN",
		Name:      "Главный операционный счёт Артели",
		Type:      AccountOperational,
		Balance:   254000.0,
		Currency:  "COOP_RUB",
		UpdatedAt: now,
	}
	s.Accounts["ACC-LABOR-POOL"] = &Account{
		ID:        "ACC-LABOR-POOL",
		Name:      "Пул взаимного учёта трудочасов",
		Type:      AccountLaborHours,
		Balance:   124.0,
		Currency:  "LABOR_HOUR",
		UpdatedAt: now,
	}
}

func (s *Store) save() error {
	stateFile := filepath.Join(s.dataDir, "iota_state.json")
	data, err := json.MarshalIndent(s, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(stateFile, data, 0644)
}

func (s *Store) load(path string) error {
	data, err := os.ReadFile(path)
	if err != nil {
		return err
	}
	return json.Unmarshal(data, s)
}
