// Package main — cola_symbiosis.go: Модуль глубокого симбиоза IOTA-SDK с COL-A (СОЛА).
// Реализует криптографическую состыковку:
// - Нотариат производственных нарядов, чертежей и паспортов оборудования в блокчейн-реестре COL-A.
// - Выпуск и учет трудочасов (LABOR_HOUR) мастеров при закрытии смен.
// - Взаимная верификация персон через Web-of-Trust COL-A.
// - Выставление складских партий на безкомиссионный DEX-обмен.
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

type ColaSymbiosis struct {
	ColaURL    string
	Store      *Store
	HTTPClient *http.Client
}

func NewColaSymbiosis(colaURL string, store *Store) *ColaSymbiosis {
	if colaURL == "" {
		colaURL = "http://127.0.0.1:9067"
	}
	return &ColaSymbiosis{
		ColaURL: colaURL,
		Store:   store,
		HTTPClient: &http.Client{
			Timeout: 4 * time.Second,
		},
	}
}

// GetStatus опрашивает узел COL-A (СОЛА) и возвращает статус симбиоза
func (cs *ColaSymbiosis) GetStatus() ColaSymbiosisStatus {
	status := ColaSymbiosisStatus{
		Connected:         false,
		ColaNodeURL:       cs.ColaURL,
		Mode:              "SYMBIONT_ACTIVE",
		LastSyncTimestamp: time.Now().Unix(),
	}

	resp, err := cs.HTTPClient.Get(cs.ColaURL + "/api/v1/cola/status")
	if err != nil {
		// Fallback
		resp, err = cs.HTTPClient.Get(cs.ColaURL + "/api/v1/erachain/status")
		if err != nil {
			return status
		}
	}
	defer resp.Body.Close()

	var payload struct {
		Status string `json:"status"`
		Node   struct {
			NodeID         string `json:"node_id"`
			Address        string `json:"address"`
			BlockHeight    int64  `json:"block_height"`
			TotalNotarized int    `json:"total_notarized"`
		} `json:"node"`
	}

	if err := json.NewDecoder(resp.Body).Decode(&payload); err == nil && payload.Status == "OK" {
		status.Connected = true
		status.NodeID = payload.Node.NodeID
		status.NodeAddress = payload.Node.Address
		status.BlockHeight = payload.Node.BlockHeight
		status.TotalNotarizedInCola = payload.Node.TotalNotarized
	}

	// Подсчет трудочасов, переданных в реестр
	cs.Store.mu.RLock()
	var totalLabor float64
	for _, e := range cs.Store.Employees {
		totalLabor += e.TotalLaborHours
	}
	cs.Store.mu.RUnlock()
	status.TotalLaborTransferred = totalLabor

	return status
}

// CertifyWorkOrder нотариально заверяет выполненный наряд IOTA-SDK в реестре COL-A (СОЛА)
func (cs *ColaSymbiosis) CertifyWorkOrder(woID string, authorName string) (*WorkOrder, error) {
	cs.Store.mu.Lock()
	defer cs.Store.mu.Unlock()

	wo, exists := cs.Store.WorkOrders[woID]
	if !exists {
		return nil, fmt.Errorf("наряд %s не найден", woID)
	}

	if authorName == "" {
		if emp, ok := cs.Store.Employees[wo.AssignedTo]; ok {
			authorName = emp.Name
		} else {
			authorName = "Артель Варанаси // Цех"
		}
	}

	// Вычисление детерминированного SHA-256 отпечатка наряда и спецификации
	hasher := sha256.New()
	hasher.Write([]byte(fmt.Sprintf("%s:%s:%s:%.2f:%d", wo.ID, wo.Title, wo.TargetMachine, wo.ActualHours, wo.CreatedAt)))
	for _, item := range wo.BOMItems {
		hasher.Write([]byte(fmt.Sprintf(":%s:%.1f", item.SKU, item.AllocatedQty)))
	}
	docHash := hex.EncodeToString(hasher.Sum(nil))

	// Отправка транзакции нотариата в COL-A (СОЛА)
	reqBody, _ := json.Marshal(map[string]string{
		"doc_hash":    docHash,
		"title":       fmt.Sprintf("IOTA-SDK Наряд [%s] %s", wo.ID, wo.Title),
		"doc_type":    "WORK_ORDER_CERT",
		"author_name": authorName,
		"license":     "CERN-OHL-S-v2",
		"payload_uri": fmt.Sprintf("iota://work-orders/%s", wo.ID),
	})

	certResp, err := cs.HTTPClient.Post(cs.ColaURL+"/api/v1/cola/notary/certify", "application/json", bytes.NewBuffer(reqBody))
	if err != nil {
		// Fallback к legacy
		certResp, err = cs.HTTPClient.Post(cs.ColaURL+"/api/v1/erachain/notary/certify", "application/json", bytes.NewBuffer(reqBody))
		if err != nil {
			return nil, fmt.Errorf("ошибка вызова нотариата COL-A: %w", err)
		}
	}
	defer certResp.Body.Close()

	var result struct {
		Status string `json:"status"`
		TxHash string `json:"tx_hash"`
	}
	if err := json.NewDecoder(certResp.Body).Decode(&result); err != nil || result.Status != "OK" {
		return nil, fmt.Errorf("узел COL-A отклонил нотариат: status=%s", result.Status)
	}

	// Фиксация в локальном наряде
	wo.ColaNotaryTxHash = result.TxHash
	wo.Status = OrderStatusNotarizedInCola
	wo.CompletedAt = time.Now().Unix()

	// Начисление трудочасов мастеру в IOTA и фиксация вклада
	if emp, ok := cs.Store.Employees[wo.AssignedTo]; ok {
		emp.TotalLaborHours += wo.ActualHours
		emp.ReputationScore += 1.5
	}

	_ = cs.Store.save()
	log.Printf("[IOTA-COL-A Симбиоз] Наряд %s успешно заверен в COL-A! TxHash: %s", wo.ID, result.TxHash[:12])
	return wo, nil
}

// TokenizeProductInCola регистрирует или обновляет отпечаток изделия в COL-A
func (cs *ColaSymbiosis) TokenizeProductInCola(sku string) (*Product, error) {
	cs.Store.mu.Lock()
	defer cs.Store.mu.Unlock()

	p, exists := cs.Store.Products[sku]
	if !exists {
		return nil, fmt.Errorf("изделие %s не найдено", sku)
	}

	// Вычисление отпечатка детали
	h := sha256.Sum256([]byte(fmt.Sprintf("%s:%s:%s:%.2f", p.SKU, p.Name, p.Category, p.PriceCOOP)))
	docHash := hex.EncodeToString(h[:])

	reqBody, _ := json.Marshal(map[string]string{
		"doc_hash":    docHash,
		"title":       fmt.Sprintf("IOTA-SDK Складской Компонент [%s] %s", p.SKU, p.Name),
		"doc_type":    "WAREHOUSE_PRODUCT_BOM",
		"author_name": "Конструкторское Бюро Артели",
		"license":     "CERN-OHL-S-v2",
		"payload_uri": fmt.Sprintf("iota://products/%s", p.SKU),
	})

	resp, err := cs.HTTPClient.Post(cs.ColaURL+"/api/v1/cola/notary/certify", "application/json", bytes.NewBuffer(reqBody))
	if err == nil {
		defer resp.Body.Close()
		p.DrawingDocHash = docHash
		_ = cs.Store.save()
	}
	return p, err
}

// ForwardDistributedOrderToFederation отправляет межобщинный наряд в содружественный фаблаб через COL-A IBC Gateway
func (cs *ColaSymbiosis) ForwardDistributedOrderToFederation(channelID string, woID string) error {
	cs.Store.mu.RLock()
	wo, exists := cs.Store.WorkOrders[woID]
	cs.Store.mu.RUnlock()

	if !exists {
		return fmt.Errorf("наряд %s не найден", woID)
	}

	var sku string
	var qty float64 = 1.0
	if len(wo.BOMItems) > 0 {
		sku = wo.BOMItems[0].SKU
		qty = wo.BOMItems[0].RequiredQty
	} else {
		sku = "SKU-" + wo.ID
	}

	payload := map[string]interface{}{
		"channel_id":  channelID,
		"packet_type": "DISTRIBUTED_ORDER",
		"payload": map[string]interface{}{
			"work_order_id":  wo.ID,
			"component_sku":  sku,
			"component_name": wo.Title,
			"quantity":       qty,
			"hours_promised": wo.RequiredHours,
			"target_machine": wo.TargetMachine,
			"license":        "CERN-OHL-S-v2",
		},
	}

	data, err := json.Marshal(payload)
	if err != nil {
		return err
	}

	resp, err := cs.HTTPClient.Post(cs.ColaURL+"/api/v1/cola/federation/ibc/send", "application/json", bytes.NewBuffer(data))
	if err != nil {
		return fmt.Errorf("сбой связи со шлюзом COL-A IBC: %w", err)
	}
	defer resp.Body.Close()

	if resp.StatusCode != http.StatusOK {
		return fmt.Errorf("шлюз COL-A IBC отклонил передачу: HTTP %d", resp.StatusCode)
	}

	log.Printf("[IOTA-COL-A Симбиоз] Распределённый наряд %s передан в федеративный канал %s", woID, channelID)
	return nil
}

// GetFederationStatus опрашивает сводку межобщинной состыковки из COL-A
func (cs *ColaSymbiosis) GetFederationStatus() (map[string]interface{}, error) {
	resp, err := cs.HTTPClient.Get(cs.ColaURL + "/api/v1/cola/federation/status")
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()

	var result map[string]interface{}
	if err := json.NewDecoder(resp.Body).Decode(&result); err != nil {
		return nil, err
	}
	return result, nil
}

