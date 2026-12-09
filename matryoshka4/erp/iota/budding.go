// Package main — budding.go: Архитектура «Отпочковывания» (Budding / Sovereign Edge Node).
// Позволяет выделить из монолитного комплекса Матрёшка-4.0 автономную связку:
// [IOTA-SDK ERP + COL-A (СОЛА) Trust Node + Symbiosis Bridge],
// которую можно развернуть на любом отдельном устройстве (станок ЧПУ, планшет мастера,
// бортовой контроллер трактора, цеховой микрокомпьютер Raspberry Pi).
// Отпочкованный узел действует автономно без сети и сливается с материнским комплексом при подключении.
package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"log"
	"net/http"
	"time"
)

type BuddingEngine struct {
	Store      *Store
	HTTPClient *http.Client
}

func NewBuddingEngine(store *Store) *BuddingEngine {
	return &BuddingEngine{
		Store: store,
		HTTPClient: &http.Client{
			Timeout: 5 * time.Second,
		},
	}
}

// CreatePackage формирует портативный манифест и набор данных для отпочковывания на новое устройство
func (be *BuddingEngine) CreatePackage(deviceName string, devType DeviceType) (*BuddingPackage, error) {
	be.Store.mu.RLock()
	defer be.Store.mu.RUnlock()

	h := sha256.New()
	h.Write([]byte(fmt.Sprintf("%s:%s:%d", deviceName, devType, time.Now().UnixNano())))
	pkgID := fmt.Sprintf("PKG-%s", hex.EncodeToString(h.Sum(nil))[:12])

	prods := make([]Product, 0, len(be.Store.Products))
	for _, p := range be.Store.Products {
		prods = append(prods, *p)
	}

	orders := make([]WorkOrder, 0)
	for _, wo := range be.Store.WorkOrders {
		if wo.Status != OrderStatusCompleted && wo.Status != OrderStatusNotarizedInCola {
			orders = append(orders, *wo)
		}
	}

	workers := make([]Employee, 0, len(be.Store.Employees))
	for _, e := range be.Store.Employees {
		workers = append(workers, *e)
	}

	seed := fmt.Sprintf("EDGE-SEED-%s-%d", deviceName, time.Now().Unix())

	pkg := &BuddingPackage{
		PackageID:        pkgID,
		TargetDeviceName: deviceName,
		TargetDeviceType: devType,
		ParentHubURL:     be.Store.NodeInfo.ParentHubURL,
		InitialProducts:  prods,
		AssignedOrders:   orders,
		AssignedWorkers:  workers,
		LocalSeed:        seed,
		CreatedAt:        time.Now().Unix(),
		ManifestVersion:  "4.0-budding-v1",
	}

	log.Printf("[Отпочковывание] Сформирован автономный пакет %s для устройства '%s' (Тип: %s)", pkgID, deviceName, devType)
	return pkg, nil
}

// GenerateDelta собирает все локальные изменения отпочкованного узла для отправки в материнский комплекс
func (be *BuddingEngine) GenerateDelta() (*BuddingDelta, error) {
	be.Store.mu.Lock()
	defer be.Store.mu.Unlock()

	h := sha256.New()
	h.Write([]byte(fmt.Sprintf("%s:%d", be.Store.NodeInfo.NodeID, time.Now().UnixNano())))
	deltaID := fmt.Sprintf("DLT-%s", hex.EncodeToString(h.Sum(nil))[:12])

	completedOrders := make([]WorkOrder, 0)
	for _, wo := range be.Store.WorkOrders {
		if wo.Status == OrderStatusCompleted || wo.Status == OrderStatusNotarizedInCola {
			completedOrders = append(completedOrders, *wo)
		}
	}

	delta := &BuddingDelta{
		DeltaID:             deltaID,
		SourceNodeID:        be.Store.NodeInfo.NodeID,
		Timestamp:           time.Now().Unix(),
		StockMovements:      be.Store.Movements,
		CompletedWorkOrders: completedOrders,
		LoggedShifts:        be.Store.Shifts,
		Notes:               fmt.Sprintf("Синхронизация отпочкованного узла '%s'", be.Store.NodeInfo.DeviceName),
		Applied:             false,
	}

	be.Store.PendingDeltas = append(be.Store.PendingDeltas, *delta)
	be.Store.NodeInfo.UnsyncedDeltasCount = len(be.Store.PendingDeltas)
	_ = be.Store.save()

	return delta, nil
}

// ApplyDelta выполняет слияние дельты отпочковавшегося устройства в материнский комплекс
func (be *BuddingEngine) ApplyDelta(delta *BuddingDelta) error {
	be.Store.mu.Lock()
	defer be.Store.mu.Unlock()

	if _, exists := be.Store.AppliedDeltas[delta.DeltaID]; exists {
		return fmt.Errorf("дельта %s уже была применена ранее", delta.DeltaID)
	}

	// 1. Слияние складских перемещений
	for _, m := range delta.StockMovements {
		if prod, ok := be.Store.Products[m.ProductSKU]; ok {
			if m.Type == MovementConsumption {
				prod.QuantityInStock -= m.Quantity
				if prod.QuantityInStock < 0 {
					prod.QuantityInStock = 0
				}
			} else if m.Type == MovementReceipt {
				prod.QuantityInStock += m.Quantity
			}
		}
		be.Store.Movements = append(be.Store.Movements, m)
	}

	// 2. Слияние статусов нарядов
	for _, wo := range delta.CompletedWorkOrders {
		if existing, ok := be.Store.WorkOrders[wo.ID]; ok {
			existing.Status = wo.Status
			existing.ActualHours = wo.ActualHours
			existing.CompletedAt = wo.CompletedAt
			existing.ColaNotaryTxHash = wo.ColaNotaryTxHash
			existing.ColaBlockHeight = wo.ColaBlockHeight
		} else {
			be.Store.WorkOrders[wo.ID] = &wo
		}
	}

	// 3. Слияние смен и начисление часов мастерам
	for _, shift := range delta.LoggedShifts {
		if emp, ok := be.Store.Employees[shift.EmployeeID]; ok {
			emp.TotalLaborHours += shift.HoursSpent
		}
		be.Store.Shifts = append(be.Store.Shifts, shift)
	}

	delta.Applied = true
	be.Store.AppliedDeltas[delta.DeltaID] = time.Now().Unix()
	_ = be.Store.save()

	log.Printf("[Отпочковывание] Дельта %s от узла '%s' успешно слита с материнским комплексом! (Нарядов: %d, Движений: %d)",
		delta.DeltaID, delta.SourceNodeID, len(delta.CompletedWorkOrders), len(delta.StockMovements))
	return nil
}

// SyncWithHub связывается с материнским сервером и производит взаимную репликацию
func (be *BuddingEngine) SyncWithHub(hubURL string) (*BuddingDelta, error) {
	if hubURL == "" {
		hubURL = be.Store.NodeInfo.ParentHubURL
	}

	delta, err := be.GenerateDelta()
	if err != nil {
		return nil, err
	}

	body, _ := json.Marshal(delta)
	targetURL := fmt.Sprintf("%s/api/v1/budding/delta/receive", hubURL)

	resp, err := be.HTTPClient.Post(targetURL, "application/json", bytes.NewBuffer(body))
	if err != nil {
		return delta, fmt.Errorf("материнский хаб %s недоступен (узел работает автономно): %w", hubURL, err)
	}
	defer resp.Body.Close()

	if resp.StatusCode == http.StatusOK {
		be.Store.mu.Lock()
		be.Store.NodeInfo.LastHubContact = time.Now().Unix()
		be.Store.NodeInfo.UnsyncedDeltasCount = 0
		_ = be.Store.save()
		be.Store.mu.Unlock()
		log.Printf("[Отпочковывание] Успешная состыковка и слияние с хабом %s!", hubURL)
	}
	return delta, nil
}
