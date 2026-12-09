// Package main — api.go: HTTP REST API модулей IOTA-SDK.
// Предоставляет интерфейсы для Склада, Нарядов, Кадров, Финансов,
// Симбиоза с COL-A (СОЛА) и операций Отпочковывания.
package main

import (
	"encoding/json"
	"fmt"
	"net/http"
	"strings"
	"time"
)

type API struct {
	Store     *Store
	Cola      *ColaSymbiosis
	Budding   *BuddingEngine
	StartTime int64
}

func NewAPI(store *Store, cola *ColaSymbiosis, budding *BuddingEngine) *API {
	return &API{
		Store:     store,
		Cola:      cola,
		Budding:   budding,
		StartTime: time.Now().Unix(),
	}
}

func (api *API) sendJSON(w http.ResponseWriter, status int, data interface{}) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(data)
}

func (api *API) RegisterRoutes(mux *http.ServeMux) {
	// 1. Health & Status
	mux.HandleFunc("/health", api.handleHealth)
	mux.HandleFunc("/api/v1/status", api.handleStatus)

	// 2. Склад (Warehouse)
	mux.HandleFunc("/api/v1/warehouse/products", api.handleProducts)
	mux.HandleFunc("/api/v1/warehouse/move", api.handleStockMove)

	// 3. Проекты и наряды (Projects / OFacT)
	mux.HandleFunc("/api/v1/projects/work-orders", api.handleWorkOrders)
	mux.HandleFunc("/api/v1/projects/work-orders/", api.handleWorkOrderActions)

	// 4. Кадры и трудочасы (HRM)
	mux.HandleFunc("/api/v1/hrm/employees", api.handleEmployees)
	mux.HandleFunc("/api/v1/hrm/shifts", api.handleShifts)

	// 5. Финансы (Finance)
	mux.HandleFunc("/api/v1/finance/accounts", api.handleAccounts)

	// 6. Симбиоз с COL-A (СОЛА)
	mux.HandleFunc("/api/v1/symbiosis/cola", api.handleColaStatus)
	mux.HandleFunc("/api/v1/symbiosis/cola/certify", api.handleColaCertify)
	mux.HandleFunc("/api/v1/symbiosis/cola/federation", api.handleColaFederation)
	mux.HandleFunc("/api/v1/symbiosis/cola/federation/order", api.handleColaFederationOrder)

	// 7. Отпочковывание (Budding / Sovereign Edge)
	mux.HandleFunc("/api/v1/budding/status", api.handleBuddingStatus)
	mux.HandleFunc("/api/v1/budding/package", api.handleBuddingPackage)
	mux.HandleFunc("/api/v1/budding/delta/generate", api.handleBuddingDeltaGenerate)
	mux.HandleFunc("/api/v1/budding/delta/receive", api.handleBuddingDeltaReceive)
	mux.HandleFunc("/api/v1/budding/sync", api.handleBuddingSync)
}

func (api *API) handleHealth(w http.ResponseWriter, r *http.Request) {
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":      "OK",
		"service":     "iota-sdk",
		"version":     "v0.5.6-sovereign",
		"uptime_sec":  time.Now().Unix() - api.StartTime,
		"node_id":     api.Store.NodeInfo.NodeID,
		"mode":        api.Store.NodeInfo.Mode,
		"symbiosis":   "COL-A (СОЛА)",
	})
}

func (api *API) handleStatus(w http.ResponseWriter, r *http.Request) {
	api.Store.mu.RLock()
	totalProducts := len(api.Store.Products)
	totalOrders := len(api.Store.WorkOrders)
	totalEmployees := len(api.Store.Employees)
	nodeInfo := api.Store.NodeInfo
	api.Store.mu.RUnlock()

	colaStatus := api.Cola.GetStatus()
	nodeInfo.UptimeSec = time.Now().Unix() - api.StartTime

	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":          "OK",
		"node":            nodeInfo,
		"total_products":  totalProducts,
		"total_orders":    totalOrders,
		"total_employees": totalEmployees,
		"cola_symbiosis":  colaStatus,
	})
}

// ----------------------------------------------------------------------------
// Склад
// ----------------------------------------------------------------------------

func (api *API) handleProducts(w http.ResponseWriter, r *http.Request) {
	api.Store.mu.Lock()
	defer api.Store.mu.Unlock()

	if r.Method == http.MethodPost {
		var p Product
		if err := json.NewDecoder(r.Body).Decode(&p); err != nil {
			api.sendJSON(w, http.StatusBadRequest, map[string]string{"error": "неверный JSON"})
			return
		}
		if p.SKU == "" {
			api.sendJSON(w, http.StatusBadRequest, map[string]string{"error": "SKU обязателен"})
			return
		}
		p.CreatedAt = time.Now().Unix()
		api.Store.Products[p.SKU] = &p
		_ = api.Store.save()
		api.sendJSON(w, http.StatusCreated, p)
		return
	}

	prods := make([]*Product, 0, len(api.Store.Products))
	for _, p := range api.Store.Products {
		prods = append(prods, p)
	}
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":   "OK",
		"count":    len(prods),
		"products": prods,
	})
}

func (api *API) handleStockMove(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		api.sendJSON(w, http.StatusMethodNotAllowed, map[string]string{"error": "POST only"})
		return
	}

	var m StockMovement
	if err := json.NewDecoder(r.Body).Decode(&m); err != nil {
		api.sendJSON(w, http.StatusBadRequest, map[string]string{"error": "неверный JSON"})
		return
	}

	api.Store.mu.Lock()
	defer api.Store.mu.Unlock()

	prod, exists := api.Store.Products[m.ProductSKU]
	if !exists {
		api.sendJSON(w, http.StatusNotFound, map[string]string{"error": "товар не найден"})
		return
	}

	if m.Type == MovementConsumption {
		if prod.QuantityInStock < m.Quantity {
			api.sendJSON(w, http.StatusBadRequest, map[string]string{"error": "недостаточно остатка на складе"})
			return
		}
		prod.QuantityInStock -= m.Quantity
	} else if m.Type == MovementReceipt {
		prod.QuantityInStock += m.Quantity
	}

	m.ID = fmt.Sprintf("MOV-%d", time.Now().UnixNano()%1000000)
	m.Timestamp = time.Now().Unix()
	api.Store.Movements = append(api.Store.Movements, m)
	_ = api.Store.save()

	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":   "OK",
		"movement": m,
		"product":  prod,
	})
}

// ----------------------------------------------------------------------------
// Проекты и наряды
// ----------------------------------------------------------------------------

func (api *API) handleWorkOrders(w http.ResponseWriter, r *http.Request) {
	api.Store.mu.Lock()
	defer api.Store.mu.Unlock()

	if r.Method == http.MethodPost {
		var wo WorkOrder
		if err := json.NewDecoder(r.Body).Decode(&wo); err != nil {
			api.sendJSON(w, http.StatusBadRequest, map[string]string{"error": "неверный JSON"})
			return
		}
		if wo.ID == "" {
			wo.ID = fmt.Sprintf("WO-%d", time.Now().Unix()%100000)
		}
		wo.Status = OrderStatusPlanned
		wo.CreatedAt = time.Now().Unix()
		api.Store.WorkOrders[wo.ID] = &wo
		_ = api.Store.save()
		api.sendJSON(w, http.StatusCreated, wo)
		return
	}

	orders := make([]*WorkOrder, 0, len(api.Store.WorkOrders))
	for _, o := range api.Store.WorkOrders {
		orders = append(orders, o)
	}
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status": "OK",
		"count":  len(orders),
		"orders": orders,
	})
}

func (api *API) handleWorkOrderActions(w http.ResponseWriter, r *http.Request) {
	path := strings.TrimPrefix(r.URL.Path, "/api/v1/projects/work-orders/")
	parts := strings.Split(path, "/")
	woID := parts[0]

	if len(parts) >= 2 && parts[1] == "complete" && r.Method == http.MethodPost {
		// Завершение наряда с автоматическим нотариатом в COL-A (СОЛА)
		var req struct {
			AuthorName  string  `json:"author_name"`
			ActualHours float64 `json:"actual_hours"`
		}
		_ = json.NewDecoder(r.Body).Decode(&req)

		api.Store.mu.Lock()
		if wo, ok := api.Store.WorkOrders[woID]; ok && req.ActualHours > 0 {
			wo.ActualHours = req.ActualHours
		}
		api.Store.mu.Unlock()

		certifiedWO, err := api.Cola.CertifyWorkOrder(woID, req.AuthorName)
		if err != nil {
			api.sendJSON(w, http.StatusInternalServerError, map[string]string{"error": err.Error()})
			return
		}
		api.sendJSON(w, http.StatusOK, map[string]interface{}{
			"status":     "OK",
			"message":    "Наряд успешно завершен и нотариально заверен в COL-A (СОЛА)",
			"work_order": certifiedWO,
		})
		return
	}

	api.Store.mu.RLock()
	wo, exists := api.Store.WorkOrders[woID]
	api.Store.mu.RUnlock()

	if !exists {
		api.sendJSON(w, http.StatusNotFound, map[string]string{"error": "наряд не найден"})
		return
	}
	api.sendJSON(w, http.StatusOK, wo)
}

// ----------------------------------------------------------------------------
// Кадры (HRM)
// ----------------------------------------------------------------------------

func (api *API) handleEmployees(w http.ResponseWriter, r *http.Request) {
	api.Store.mu.RLock()
	defer api.Store.mu.RUnlock()

	emps := make([]*Employee, 0, len(api.Store.Employees))
	for _, e := range api.Store.Employees {
		emps = append(emps, e)
	}
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":    "OK",
		"count":     len(emps),
		"employees": emps,
	})
}

func (api *API) handleShifts(w http.ResponseWriter, r *http.Request) {
	if r.Method == http.MethodPost {
		var s LaborShift
		if err := json.NewDecoder(r.Body).Decode(&s); err != nil {
			api.sendJSON(w, http.StatusBadRequest, map[string]string{"error": "неверный JSON"})
			return
		}
		s.ID = fmt.Sprintf("SH-%d", time.Now().UnixNano()%100000)
		s.Status = ShiftApproved
		s.Timestamp = time.Now().Unix()

		api.Store.mu.Lock()
		if emp, ok := api.Store.Employees[s.EmployeeID]; ok {
			emp.TotalLaborHours += s.HoursSpent
		}
		api.Store.Shifts = append(api.Store.Shifts, s)
		_ = api.Store.save()
		api.Store.mu.Unlock()

		api.sendJSON(w, http.StatusCreated, s)
		return
	}

	api.Store.mu.RLock()
	defer api.Store.mu.RUnlock()
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status": "OK",
		"shifts": api.Store.Shifts,
	})
}

// ----------------------------------------------------------------------------
// Финансы
// ----------------------------------------------------------------------------

func (api *API) handleAccounts(w http.ResponseWriter, r *http.Request) {
	api.Store.mu.RLock()
	defer api.Store.mu.RUnlock()

	accs := make([]*Account, 0, len(api.Store.Accounts))
	for _, a := range api.Store.Accounts {
		accs = append(accs, a)
	}
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":   "OK",
		"accounts": accs,
	})
}

// ----------------------------------------------------------------------------
// Симбиоз с COL-A
// ----------------------------------------------------------------------------

func (api *API) handleColaStatus(w http.ResponseWriter, r *http.Request) {
	st := api.Cola.GetStatus()
	api.sendJSON(w, http.StatusOK, st)
}

func (api *API) handleColaCertify(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		api.sendJSON(w, http.StatusMethodNotAllowed, map[string]string{"error": "POST only"})
		return
	}
	var req struct {
		WorkOrderID string `json:"work_order_id"`
		AuthorName  string `json:"author_name"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil || req.WorkOrderID == "" {
		api.sendJSON(w, http.StatusBadRequest, map[string]string{"error": "work_order_id обязателен"})
		return
	}

	wo, err := api.Cola.CertifyWorkOrder(req.WorkOrderID, req.AuthorName)
	if err != nil {
		api.sendJSON(w, http.StatusInternalServerError, map[string]string{"error": err.Error()})
		return
	}
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":     "OK",
		"work_order": wo,
	})
}

func (api *API) handleColaFederation(w http.ResponseWriter, r *http.Request) {
	fed, err := api.Cola.GetFederationStatus()
	if err != nil {
		api.sendJSON(w, http.StatusOK, map[string]interface{}{
			"status": "UNAVAILABLE",
			"error":  err.Error(),
		})
		return
	}
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":     "OK",
		"federation": fed,
	})
}

func (api *API) handleColaFederationOrder(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		api.sendJSON(w, http.StatusMethodNotAllowed, map[string]string{"error": "POST only"})
		return
	}
	var req struct {
		ChannelID   string `json:"channel_id"`
		WorkOrderID string `json:"work_order_id"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil || req.WorkOrderID == "" {
		api.sendJSON(w, http.StatusBadRequest, map[string]string{"error": "work_order_id обязателен"})
		return
	}
	if req.ChannelID == "" {
		req.ChannelID = "channel-km-01"
	}

	if err := api.Cola.ForwardDistributedOrderToFederation(req.ChannelID, req.WorkOrderID); err != nil {
		api.sendJSON(w, http.StatusInternalServerError, map[string]string{"error": err.Error()})
		return
	}

	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":        "OK",
		"channel_id":    req.ChannelID,
		"work_order_id": req.WorkOrderID,
		"message":       "Наряд передан в содружественный фаблаб через COL-A IBC шлюз",
	})
}

// ----------------------------------------------------------------------------
// Отпочковывание (Budding)
// ----------------------------------------------------------------------------

func (api *API) handleBuddingStatus(w http.ResponseWriter, r *http.Request) {
	api.Store.mu.RLock()
	info := api.Store.NodeInfo
	info.UptimeSec = time.Now().Unix() - api.StartTime
	pendingCount := len(api.Store.PendingDeltas)
	appliedCount := len(api.Store.AppliedDeltas)
	api.Store.mu.RUnlock()

	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":          "OK",
		"node_info":       info,
		"pending_deltas":  pendingCount,
		"applied_deltas":  appliedCount,
		"sovereign_logic": "Автономный узел действует полноценно на любом устройстве и сливается с целым при связи",
	})
}

func (api *API) handleBuddingPackage(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		api.sendJSON(w, http.StatusMethodNotAllowed, map[string]string{"error": "POST only"})
		return
	}
	var req struct {
		DeviceName string     `json:"device_name"`
		DeviceType DeviceType `json:"device_type"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		api.sendJSON(w, http.StatusBadRequest, map[string]string{"error": "неверный JSON"})
		return
	}
	if req.DeviceName == "" {
		req.DeviceName = "edge-terminal-01"
	}
	if req.DeviceType == "" {
		req.DeviceType = DeviceTerminal
	}

	pkg, err := api.Budding.CreatePackage(req.DeviceName, req.DeviceType)
	if err != nil {
		api.sendJSON(w, http.StatusInternalServerError, map[string]string{"error": err.Error()})
		return
	}
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":  "OK",
		"package": pkg,
	})
}

func (api *API) handleBuddingDeltaGenerate(w http.ResponseWriter, r *http.Request) {
	delta, err := api.Budding.GenerateDelta()
	if err != nil {
		api.sendJSON(w, http.StatusInternalServerError, map[string]string{"error": err.Error()})
		return
	}
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status": "OK",
		"delta":  delta,
	})
}

func (api *API) handleBuddingDeltaReceive(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		api.sendJSON(w, http.StatusMethodNotAllowed, map[string]string{"error": "POST only"})
		return
	}
	var delta BuddingDelta
	if err := json.NewDecoder(r.Body).Decode(&delta); err != nil {
		api.sendJSON(w, http.StatusBadRequest, map[string]string{"error": "неверный JSON дельты"})
		return
	}

	if err := api.Budding.ApplyDelta(&delta); err != nil {
		api.sendJSON(w, http.StatusBadRequest, map[string]string{"error": err.Error()})
		return
	}
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":   "OK",
		"delta_id": delta.DeltaID,
		"message":  "Дельта успешно применена в материнский комплекс",
	})
}

func (api *API) handleBuddingSync(w http.ResponseWriter, r *http.Request) {
	var req struct {
		HubURL string `json:"hub_url"`
	}
	_ = json.NewDecoder(r.Body).Decode(&req)

	delta, err := api.Budding.SyncWithHub(req.HubURL)
	if err != nil {
		api.sendJSON(w, http.StatusServiceUnavailable, map[string]interface{}{
			"status":  "OFFLINE_EDGE_MODE",
			"message": err.Error(),
			"delta":   delta,
		})
		return
	}
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":  "OK",
		"message": "Синхронизация с материнским хабом завершена успешно",
		"delta":   delta,
	})
}
