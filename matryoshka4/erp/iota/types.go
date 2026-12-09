// Package main — types.go: Типы данных и доменные модели IOTA-SDK в проекте POTOK / Матрёшка-4.0.
// Реализует модульную архитектуру IOTA-SDK: Склад (Warehouse/BOM), Наряды (Projects/OFacT),
// Кадры и трудочасы (HRM), Финансы (Finance), Симбиоз с COL-A (СОЛА) и архитектуру Отпочковывания (Budding).
package main

// ----------------------------------------------------------------------------
// 1. Core & IAM
// ----------------------------------------------------------------------------

type UserRole string

const (
	RoleAdmin     UserRole = "admin"
	RoleMaster    UserRole = "master"
	RoleAssembler UserRole = "assembler"
	RoleOperator  UserRole = "operator"
	RoleObserver  UserRole = "observer"
)

type User struct {
	ID          string   `json:"id"`
	Username    string   `json:"username"`
	FullName    string   `json:"full_name"`
	Role        UserRole `json:"role"`
	ColaAddress string   `json:"cola_address"`
	CreatedAt   int64    `json:"created_at"`
}

// ----------------------------------------------------------------------------
// 2. Склад и номенклатура (Warehouse / BOM)
// ----------------------------------------------------------------------------

type ProductCategory string

const (
	CatFrame       ProductCategory = "FRAME"       // Рама, несущие элементы
	CatHydraulics  ProductCategory = "HYDRAULICS"  // Гидромоторы, распределители, РВД
	CatEngine      ProductCategory = "ENGINE"      // ДВС, силовой блок
	CatElectrical  ProductCategory = "ELECTRICAL"  // Проводка, датчики, контроллеры
	CatFasteners   ProductCategory = "FASTENERS"   // Метизы, крепеж
	CatAssembly    ProductCategory = "ASSEMBLY"    // Готовые сборочные узлы
)

type Product struct {
	ID               string          `json:"id"`
	SKU              string          `json:"sku"`
	Name             string          `json:"name"`
	Category         ProductCategory `json:"category"`
	Description      string          `json:"description"`
	Unit             string          `json:"unit"` // шт, кг, м, час
	DrawingDocHash   string          `json:"drawing_doc_hash,omitempty"`   // SHA-256 чертежа (DXF/STEP)
	DrawingColaBlock int64           `json:"drawing_cola_block,omitempty"` // Номер блока в COL-A (СОЛА)
	PriceCOOP        float64         `json:"price_coop"`                   // Себестоимость в паях
	QuantityInStock  float64         `json:"quantity_in_stock"`
	MinStock         float64         `json:"min_stock"`
	CreatedAt        int64           `json:"created_at"`
}

type MovementType string

const (
	MovementReceipt     MovementType = "RECEIPT"     // Поступление на склад
	MovementConsumption MovementType = "CONSUMPTION" // Списание в производство
	MovementTransfer    MovementType = "TRANSFER"    // Перемещение между складами/узлами
	MovementAdjustment  MovementType = "ADJUSTMENT"  // Инвентаризация
)

type StockMovement struct {
	ID          string       `json:"id"`
	ProductID   string       `json:"product_id"`
	ProductSKU  string       `json:"product_sku"`
	Quantity    float64      `json:"quantity"`
	Type        MovementType `json:"type"`
	Source      string       `json:"source"`
	Destination string       `json:"destination"`
	WorkOrderID string       `json:"work_order_id,omitempty"`
	PerformedBy string       `json:"performed_by"`
	Timestamp   int64        `json:"timestamp"`
}

// ----------------------------------------------------------------------------
// 3. Проекты и наряды на сборку (Projects / OFacT)
// ----------------------------------------------------------------------------

type WorkOrderStatus string

const (
	OrderStatusPlanned        WorkOrderStatus = "PLANNED"
	OrderStatusInProgress     WorkOrderStatus = "IN_PROGRESS"
	OrderStatusQCCheck        WorkOrderStatus = "QC_CHECK"
	OrderStatusCompleted      WorkOrderStatus = "COMPLETED"
	OrderStatusNotarizedInCola WorkOrderStatus = "NOTARIZED_IN_COLA"
)

type OrderItem struct {
	ProductID    string  `json:"product_id"`
	SKU          string  `json:"sku"`
	Name         string  `json:"name"`
	RequiredQty  float64 `json:"required_qty"`
	AllocatedQty float64 `json:"allocated_qty"`
}

type WorkOrder struct {
	ID               string          `json:"id"`
	Title            string          `json:"title"`
	TargetMachine    string          `json:"target_machine"` // LIFETRAC_V1, POWERCUBE_V1
	AssignedTo       string          `json:"assigned_to"`    // EmployeeID
	Status           WorkOrderStatus `json:"status"`
	RequiredHours    float64         `json:"required_hours"`
	ActualHours      float64         `json:"actual_hours"`
	BOMItems         []OrderItem     `json:"bom_items"`
	ColaNotaryTxHash string          `json:"cola_notary_tx_hash,omitempty"`
	ColaBlockHeight  int64           `json:"cola_block_height,omitempty"`
	CatenaPassportID string          `json:"catena_passport_id,omitempty"`
	TechMapURI       string          `json:"tech_map_uri,omitempty"`
	CreatedAt        int64           `json:"created_at"`
	CompletedAt      int64           `json:"completed_at,omitempty"`
}

// ----------------------------------------------------------------------------
// 4. Кадры и трудочасы (HRM / Labor)
// ----------------------------------------------------------------------------

type Employee struct {
	ID                  string  `json:"id"`
	Name                string  `json:"name"`
	SkillLevel          int     `json:"skill_level"` // Разряд (1..6)
	Workshop            string  `json:"workshop"`    // Мехцех, Сварка, Гидравлика, Электрика
	ColaAddress         string  `json:"cola_address"`
	TotalLaborHours     float64 `json:"total_labor_hours"`
	PendingColaTransfer float64 `json:"pending_cola_transfer"`
	ReputationScore     float64 `json:"reputation_score"`
	CreatedAt           int64   `json:"created_at"`
}

type ShiftStatus string

const (
	ShiftLogged            ShiftStatus = "LOGGED"
	ShiftApproved          ShiftStatus = "APPROVED"
	ShiftTransferredToCola ShiftStatus = "TRANSFERRED_TO_COLA"
)

type LaborShift struct {
	ID          string      `json:"id"`
	EmployeeID  string      `json:"employee_id"`
	WorkOrderID string      `json:"work_order_id"`
	HoursSpent  float64     `json:"hours_spent"`
	Description string      `json:"description"`
	Status      ShiftStatus `json:"status"`
	ColaTxHash  string      `json:"cola_tx_hash,omitempty"`
	Date        string      `json:"date"`
	Timestamp   int64       `json:"timestamp"`
}

// ----------------------------------------------------------------------------
// 5. Финансы и кооперативный клиринг (Finance)
// ----------------------------------------------------------------------------

type AccountType string

const (
	AccountOperational AccountType = "OPERATIONAL" // Операционный счет артели
	AccountRepairFund  AccountType = "REPAIR_FUND"  // Фонд восстановления станков
	AccountLaborHours  AccountType = "LABOR_HOURS"  // Взаимоучет трудочасов
	AccountCoopShares  AccountType = "COOP_SHARES"  // Паевой фонд
)

type Account struct {
	ID        string      `json:"id"`
	Name      string      `json:"name"`
	Type      AccountType `json:"type"`
	Balance   float64     `json:"balance"`
	Currency  string      `json:"currency"` // COOP_RUB, LABOR_HOUR, ERA
	UpdatedAt int64       `json:"updated_at"`
}

type FinancialTransaction struct {
	ID          string  `json:"id"`
	FromAccount string  `json:"from_account"`
	ToAccount   string  `json:"to_account"`
	Amount      float64 `json:"amount"`
	Currency    string  `json:"currency"`
	Reference   string  `json:"reference"`
	Timestamp   int64   `json:"timestamp"`
}

// ----------------------------------------------------------------------------
// 6. Симбиоз с COL-A (СОЛА)
// ----------------------------------------------------------------------------

type ColaSymbiosisStatus struct {
	Connected             bool    `json:"connected"`
	ColaNodeURL           string  `json:"cola_node_url"`
	NodeID                string  `json:"node_id"`
	NodeAddress           string  `json:"node_address"`
	BlockHeight           int64   `json:"block_height"`
	TotalNotarizedInCola  int     `json:"total_notarized_in_cola"`
	TotalLaborTransferred float64 `json:"total_labor_transferred"`
	LastSyncTimestamp     int64   `json:"last_sync_timestamp"`
	Mode                  string  `json:"mode"` // SYMBIONT_ACTIVE
}

// ----------------------------------------------------------------------------
// 7. Архитектура Отпочковывания (Budding / Sovereign Edge Node)
// ----------------------------------------------------------------------------

type BuddingMode string

const (
	BuddingModeMasterHub BuddingMode = "MASTER_HUB"  // Центральный комплекс Матрёшка 4.0 / POTOK
	BuddingModeEdge      BuddingMode = "EDGE_DEVICE" // Отпочкованный автономный узел на отдельном устройстве
)

type DeviceType string

const (
	DeviceCNC        DeviceType = "CNC_MACHINE"       // Станок ЧПУ (плазморез, токарный, фрезер)
	DeviceTerminal   DeviceType = "ASSEMBLY_TERMINAL" // Цеховой терминал / планшет мастера
	DeviceField      DeviceType = "FIELD_TRACTOR"     // Бортовой контроллер трактора в поле
	DeviceWorkshopPi DeviceType = "WORKSHOP_PI"       // Микрокомпьютер артели (Raspberry / Orange Pi)
)

type BuddingNodeInfo struct {
	NodeID             string      `json:"node_id"`
	DeviceName         string      `json:"device_name"`
	DeviceType         DeviceType  `json:"device_type"`
	Mode               BuddingMode `json:"mode"`
	ParentHubURL       string      `json:"parent_hub_url"`
	IsAutonomous       bool        `json:"is_autonomous"`
	LocalColaNodePort  int         `json:"local_cola_node_port"`
	UnsyncedDeltasCount int        `json:"unsynced_deltas_count"`
	LastHubContact     int64       `json:"last_hub_contact"`
	UptimeSec          int64       `json:"uptime_sec"`
}

// BuddingDelta — неделимый квант отпочковавшихся изменений для слияния
type BuddingDelta struct {
	DeltaID             string          `json:"delta_id"`
	SourceNodeID        string          `json:"source_node_id"`
	Timestamp           int64           `json:"timestamp"`
	StockMovements      []StockMovement `json:"stock_movements"`
	CompletedWorkOrders []WorkOrder     `json:"completed_work_orders"`
	LoggedShifts        []LaborShift    `json:"logged_shifts"`
	LocalColaTxHashes   []string        `json:"local_cola_tx_hashes"`
	Notes               string          `json:"notes"`
	Applied             bool            `json:"applied"`
}

// BuddingPackage — автономный пакет развёртывания для любого устройства
type BuddingPackage struct {
	PackageID        string          `json:"package_id"`
	TargetDeviceName string          `json:"target_device_name"`
	TargetDeviceType DeviceType      `json:"target_device_type"`
	ParentHubURL     string          `json:"parent_hub_url"`
	InitialProducts  []Product       `json:"initial_products"`
	AssignedOrders   []WorkOrder     `json:"assigned_orders"`
	AssignedWorkers  []Employee      `json:"assigned_workers"`
	LocalSeed        string          `json:"local_seed"`
	CreatedAt        int64           `json:"created_at"`
	ManifestVersion  string          `json:"manifest_version"`
}
