// Package main — iota_test.go: Модульные тесты функционала IOTA-SDK, симбиоза и отпочковывания.
package main

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"testing"
	"time"
)

func TestIotaWarehouseAndMovements(t *testing.T) {
	testDir := "/tmp/test_iota_wh"
	_ = os.RemoveAll(testDir)
	defer os.RemoveAll(testDir)

	store, err := NewStore(testDir, BuddingModeMasterHub, "test-hub", DeviceTerminal)
	if err != nil {
		t.Fatalf("NewStore failed: %v", err)
	}

	prod, ok := store.Products["LT-FLN-32"]
	if !ok {
		t.Fatalf("Product LT-FLN-32 not found in seed")
	}
	initialQty := prod.QuantityInStock

	// Списание 2 шт фланца в наряд
	move := StockMovement{
		ProductID:   prod.ID,
		ProductSKU:  prod.SKU,
		Quantity:    2.0,
		Type:        MovementConsumption,
		Source:      "Склад деталей",
		Destination: "Участок сборки гидросистемы",
		WorkOrderID: "WO-LT-01",
		PerformedBy: "Иван Кузнецов",
		Timestamp:   time.Now().Unix(),
	}

	prod.QuantityInStock -= move.Quantity
	store.Movements = append(store.Movements, move)

	if prod.QuantityInStock != initialQty-2.0 {
		t.Fatalf("Expected %.1f stock, got %.1f", initialQty-2.0, prod.QuantityInStock)
	}
}

func TestIotaBuddingCycle(t *testing.T) {
	hubDir := "/tmp/test_iota_hub"
	edgeDir := "/tmp/test_iota_edge"
	_ = os.RemoveAll(hubDir)
	_ = os.RemoveAll(edgeDir)
	defer os.RemoveAll(hubDir)
	defer os.RemoveAll(edgeDir)

	// 1. Инициализация материнского хаба
	hubStore, err := NewStore(hubDir, BuddingModeMasterHub, "master-hub", DeviceTerminal)
	if err != nil {
		t.Fatalf("Hub NewStore failed: %v", err)
	}
	hubBudding := NewBuddingEngine(hubStore)

	// 2. Отпочковывание нового устройства (Станок ЧПУ)
	pkg, err := hubBudding.CreatePackage("cnc-plasma-01", DeviceCNC)
	if err != nil {
		t.Fatalf("CreatePackage failed: %v", err)
	}
	if len(pkg.InitialProducts) == 0 {
		t.Fatalf("Expected non-empty products in package")
	}

	// 3. Развёртывание на отпочкованном устройстве
	edgeStore, err := NewStore(edgeDir, BuddingModeEdge, "cnc-plasma-01", DeviceCNC)
	if err != nil {
		t.Fatalf("Edge NewStore failed: %v", err)
	}
	edgeBudding := NewBuddingEngine(edgeStore)

	if !edgeStore.NodeInfo.IsAutonomous {
		t.Fatalf("Edge node must be autonomous")
	}

	// 4. Автономное выполнение наряда на отпочковавшемся станке
	wo := edgeStore.WorkOrders["WO-LT-02"]
	if wo == nil {
		t.Fatalf("WorkOrder WO-LT-02 not found on edge")
	}
	wo.Status = OrderStatusCompleted
	wo.ActualHours = 8.0
	wo.CompletedAt = time.Now().Unix()

	// 5. Формирование дельты на отпочкованном станке
	delta, err := edgeBudding.GenerateDelta()
	if err != nil {
		t.Fatalf("GenerateDelta failed: %v", err)
	}
	if len(delta.CompletedWorkOrders) == 0 {
		t.Fatalf("Expected completed work orders in delta")
	}

	// 6. Слияние дельты с материнским хабом
	err = hubBudding.ApplyDelta(delta)
	if err != nil {
		t.Fatalf("ApplyDelta failed: %v", err)
	}

	// Проверка на материнском хабе: наряд WO-LT-02 стал COMPLETED
	hubWO := hubStore.WorkOrders["WO-LT-02"]
	if hubWO.Status != OrderStatusCompleted {
		t.Fatalf("Hub WorkOrder status must be COMPLETED, got %s", hubWO.Status)
	}
}

func TestIotaColaSymbiosisMock(t *testing.T) {
	// Поднимаем mock COL-A сервер
	mockCola := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		if r.URL.Path == "/api/v1/cola/status" {
			_ = json.NewEncoder(w).Encode(map[string]interface{}{
				"status": "OK",
				"node": map[string]interface{}{
					"node_id":         "MOCK-COLA-0",
					"address":         "ERA34c0958603247678f6508693",
					"block_height":    5,
					"total_notarized": 5,
				},
			})
			return
		}
		if r.URL.Path == "/api/v1/cola/notary/certify" {
			_ = json.NewEncoder(w).Encode(map[string]interface{}{
				"status":  "OK",
				"tx_hash": "mock_tx_hash_993aab704d2e8b15ca88b2014ac9f81a7b1c2d3e4f5a6b7c",
			})
			return
		}
		http.NotFound(w, r)
	}))
	defer mockCola.Close()

	testDir := "/tmp/test_iota_cola"
	_ = os.RemoveAll(testDir)
	defer os.RemoveAll(testDir)

	store, _ := NewStore(testDir, BuddingModeMasterHub, "test-hub", DeviceTerminal)
	symbiosis := NewColaSymbiosis(mockCola.URL, store)

	// Проверка статуса состыковки
	st := symbiosis.GetStatus()
	if !st.Connected {
		t.Fatalf("Expected connected=true to mock COL-A")
	}
	if st.BlockHeight != 5 {
		t.Fatalf("Expected block height 5, got %d", st.BlockHeight)
	}

	// Проверка нотариата наряда
	wo, err := symbiosis.CertifyWorkOrder("WO-LT-01", "Иван Мастер")
	if err != nil {
		t.Fatalf("CertifyWorkOrder failed: %v", err)
	}
	if wo.Status != OrderStatusNotarizedInCola {
		t.Fatalf("Expected status NOTARIZED_IN_COLA, got %s", wo.Status)
	}
	if wo.ColaNotaryTxHash == "" {
		t.Fatalf("Expected non-empty tx_hash in work order")
	}
}
