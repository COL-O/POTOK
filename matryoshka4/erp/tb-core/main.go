package main

import (
	"crypto/ed25519"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"log"
	"net/http"
	"os"
	"strings"
	"time"

	"organism/modules/cola"
)

func NewAppState() *AppState {
	pub, priv, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		log.Fatalf("Failed to generate Ed25519 keypair: %v", err)
	}

	nodeID := "node-v4-master"
	pubHex := hex.EncodeToString(pub)

	app := &AppState{
		Node: NodeIdentity{
			NodeID:     nodeID,
			Name:       "Узел Варанаси // Сборочный цех",
			Role:       "цех",
			PublicKey:  pubHex,
			PrivateKey: priv,
			TrustLevel: "MASTER",
		},
		LamportClock: 0,
		Passports:    make(map[string]CatenaPartPassport),
		Members:      make(map[string]*MemberAccount),
		LETSTxLog:    make([]LETSTransaction, 0),
		Reservations: make(map[string]TractorReservation),
		RepairFundH:  0.0,
		Plans:        make(map[string]AssemblyPlan),
		OpLog:        make([]OpLogEntry, 0),
		Peers:        make(map[string]NodeIdentity),
	}

	// Инициализация демонстрационных соратников и узлов для проверки
	app.seedInitialData()
	return app
}

func (app *AppState) seedInitialData() {
	// 1. Участники кооператива: сумма LETS = 0 (+150 - 150 = 0)
	app.Members["master_ivan"] = &MemberAccount{
		MemberID:    "master_ivan",
		Name:        "Иван Мастер",
		NodeID:      app.Node.NodeID,
		LETSBalance: 150.0,
		TimebankH:   24.0,
		KarmaPoints: 35.0,
		SharesCount: 2,
	}
	app.Members["donor_petr"] = &MemberAccount{
		MemberID:    "donor_petr",
		Name:        "Пётр Двор",
		NodeID:      "node-v4-dvor",
		LETSBalance: -150.0,
		TimebankH:   10.0,
		KarmaPoints: 50.0,
		SharesCount: 1,
	}

	// 2. Базовые паспорта узлов
	now := time.Now().UTC()
	eng := CatenaPartPassport{
		ID:               "pass-eng-01",
		CatenaID:         "CX-ENG-490DK",
		Name:             "Дизель Lifan 2V78F (30 л.с.)",
		Category:         "engine",
		Condition:        ConditionUsed,
		RemanStatus:      RemanReady,
		ConditionPercent: 88.0,
		RemanTimeHours:   2.5,
		DistanceKm:       5.0,
		Location:         "Двор-1",
		TransferTerms:    "дар",
		Interfaces: map[string]string{
			"power_hp": "30",
			"flange":   "SAE_4",
		},
		OwnerNodeID: app.Node.NodeID,
		CreatedAt:   now,
		UpdatedAt:   now,
	}
	app.Passports[eng.ID] = eng

	pump := CatenaPartPassport{
		ID:               "pass-hyd-01",
		CatenaID:         "CX-PUMP-NSH32",
		Name:             "Насос шестерённый НШ-32",
		Category:         "hydraulics",
		Condition:        ConditionReman,
		RemanStatus:      RemanReady,
		ConditionPercent: 92.0,
		RemanTimeHours:   1.0,
		DistanceKm:       2.0,
		Location:         "Цех-Главный",
		TransferTerms:    "пай",
		Interfaces: map[string]string{
			"pressure_bar": "200",
			"shaft":        "spline_13T",
		},
		OwnerNodeID: app.Node.NodeID,
		CreatedAt:   now,
		UpdatedAt:   now,
	}
	app.Passports[pump.ID] = pump

	chassis := CatenaPartPassport{
		ID:               "pass-chs-01",
		CatenaID:         "CX-CHS-LT1",
		Name:             "Рама несущая LifeTrac V1",
		Category:         "chassis",
		Condition:        ConditionUsed,
		RemanStatus:      RemanReady,
		ConditionPercent: 85.0,
		RemanTimeHours:   3.0,
		DistanceKm:       0.5,
		Location:         "Цех-Главный",
		TransferTerms:    "бартер",
		Interfaces:       map[string]string{},
		OwnerNodeID:      app.Node.NodeID,
		CreatedAt:        now,
		UpdatedAt:        now,
	}
	app.Passports[chassis.ID] = chassis
}

func main() {
	port := os.Getenv("PORT")
	if port == "" {
		port = "3300"
	}

	app := NewAppState()
	mux := http.NewServeMux()

	// 1. Здоровье и статус
	mux.HandleFunc("/health", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		w.Write([]byte(`{"status":"healthy","service":"tb-core","matryoshka_version":"4.0"}`))
	})
	mux.HandleFunc("/ui", func(w http.ResponseWriter, r *http.Request) {
		paths := []string{"matryoshka4/core/hub/hub.html", "../../core/hub/hub.html", "core/hub/hub.html"}
		for _, p := range paths {
			if _, err := os.Stat(p); err == nil {
				http.ServeFile(w, r, p)
				return
			}
		}
		http.Error(w, "hub.html not found", http.StatusNotFound)
	})
	mux.HandleFunc("/guide", func(w http.ResponseWriter, r *http.Request) {
		paths := []string{"matryoshka4/core/hub/assembly_guide.html", "../../core/hub/assembly_guide.html", "core/hub/assembly_guide.html"}
		for _, p := range paths {
			if _, err := os.Stat(p); err == nil {
				http.ServeFile(w, r, p)
				return
			}
		}
		http.Error(w, "assembly_guide.html not found", http.StatusNotFound)
	})
	// Раздача сгенерированного сайта GitBuilding
	mux.Handle("/gitbuilding/", http.StripPrefix("/gitbuilding/", http.FileServer(http.Dir("matryoshka4/build_guide/_site"))))
	mux.HandleFunc("/ui/", func(w http.ResponseWriter, r *http.Request) {
		paths := []string{"matryoshka4/core/hub/hub.html", "../../core/hub/hub.html", "core/hub/hub.html"}
		for _, p := range paths {
			if _, err := os.Stat(p); err == nil {
				http.ServeFile(w, r, p)
				return
			}
		}
		http.Error(w, "hub.html not found", http.StatusNotFound)
	})
	mux.HandleFunc("/api/v1/status", func(w http.ResponseWriter, r *http.Request) {
		app.mu.RLock()
		defer app.mu.RUnlock()
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		json.NewEncoder(w).Encode(map[string]interface{}{
			"service":       "tb-core",
			"node":          app.Node,
			"lamport":       app.LamportClock,
			"passports":     len(app.Passports),
			"members":       len(app.Members),
			"plans":         len(app.Plans),
			"op_log_len":    len(app.OpLog),
			"repair_fund_h": app.RepairFundH,
		})
	})

	// 2. Паспорта Catena-X
	mux.HandleFunc("/api/v1/passports", app.HandlePassportsListCreate)
	mux.HandleFunc("/api/v1/passports/", app.HandlePassportByID)

	// 3. OFacT планировщик и дефицит
	mux.HandleFunc("/api/v1/ofact/plan", app.HandleOFacTPlan)
	mux.HandleFunc("/api/v1/ofact/deficit", app.HandleDeficitList)

	// 4. Кооперация (Timebank, LETS, бронь)
	mux.HandleFunc("/api/v1/coop/balances", app.HandleCoopBalances)
	mux.HandleFunc("/api/v1/coop/transfer", app.HandleCoopTransfer)
	mux.HandleFunc("/api/v1/coop/work", app.HandleCoopWorkLog)
	mux.HandleFunc("/api/v1/coop/book-tractor", app.HandleTractorBooking)

	// 5. ODK полевой сбор
	mux.HandleFunc("/api/v1/odk/formList", app.HandleODKFormList)
	mux.HandleFunc("/api/v1/odk/submission", app.HandleODKSubmission)

	// 6. Печать QR и путевых листов
	mux.HandleFunc("/api/v1/print/qr/", app.HandlePrintQR)
	mux.HandleFunc("/api/v1/print/waybill/", app.HandlePrintWaybill)

	// 7. Федерация и USB-синк
	mux.HandleFunc("/api/v4/federation/hello", app.HandleFederationHello)
	mux.HandleFunc("/api/v4/federation/sync", app.HandleFederationSync)
	mux.HandleFunc("/api/v1/usb/export", app.HandleUSBExport)
	mux.HandleFunc("/api/v1/usb/import", app.HandleUSBImport)

	// 8. Вебхук для CS-Cart (бронь узлов при заказе сборки)
	mux.HandleFunc("/api/v1/cscart-assembly", func(w http.ResponseWriter, r *http.Request) {
		var req struct {
			OrderID int    `json:"order_id"`
			Model   string `json:"model"`
			Buyer   string `json:"buyer"`
		}
		json.NewDecoder(r.Body).Decode(&req)
		plan := app.PlanAssemblyOFacT(req.Model)

		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		json.NewEncoder(w).Encode(map[string]interface{}{
			"order_id":    req.OrderID,
			"status":      "allocated",
			"plan_id":     plan.PlanID,
			"ofact_score": plan.TotalScore,
			"deficit":     plan.DeficitSlots,
		})
	})

	// 9. Мировые практики: GVCS Рецепты, Cat Reman Core Deposit, Kalundborg Симбиоз, Логистика манипулятора
	mux.HandleFunc("/api/v1/gvcs/recipes", app.HandleGVCSRecipes)
	mux.HandleFunc("/api/v1/core/exchange", app.HandleCoreExchange)
	mux.HandleFunc("/api/v1/symbiosis/flows", app.HandleSymbiosisFlows)
	mux.HandleFunc("/api/v1/logistics/manipulator-route", app.HandleManipulatorRoute)

	// 10. Valueflows (координация потребностей и наличия) и AAS v3.0 (Asset Administration Shell / Индустрия 4.0)
	mux.HandleFunc("/api/v1/valueflows/proposals", app.HandleValueflowsProposals)
	mux.HandleFunc("/api/v1/valueflows/match", app.HandleValueflowsMatch)
	mux.HandleFunc("/api/v1/aas/", app.HandleAASExport)

	// 11. Интерактивный конфигуратор техники и Dual-BOM (Эталон vs Склад)
	mux.HandleFunc("/api/v1/configurator/build", app.HandleConfigureMachine)

	// 12. SAIC Maxus C2B / Модульная стандартизация: Фланцы, Чертёж адаптера (CAD DXF/SVG) и Решатель ограничений (Poka-Yoke)
	mux.HandleFunc("/api/v1/interfaces/flanges", app.HandleFlangesCatalog)
	mux.HandleFunc("/api/v1/adapters/cad", app.HandleAdapterCAD)
	mux.HandleFunc("/api/v1/constraints/validate", app.HandleConstraintValidation)

	// 13. COL-A (СОЛА): Нотариальное заверение паспортов Catena-X и учет трудового вклада
	certifyHandler := func(w http.ResponseWriter, r *http.Request) {
		id := strings.TrimPrefix(r.URL.Path, "/api/v1/cola/certify-passport/")
		id = strings.TrimPrefix(id, "/api/v1/erachain/certify-passport/")
		app.mu.RLock()
		p, ok := app.Passports[id]
		app.mu.RUnlock()
		if !ok {
			http.Error(w, "Паспорт не найден", http.StatusNotFound)
			return
		}
		colaURL := os.Getenv("COLA_URL")
		if colaURL == "" {
			colaURL = os.Getenv("ERACHAIN_URL")
		}
		if colaURL == "" {
			colaURL = "http://127.0.0.1:9067"
		}
		client := cola.NewClient(colaURL)
		txHash, err := client.NotarizeDocument(
			fmt.Sprintf("CX-HASH-%s-%d", p.CatenaID, p.UpdatedAt.Unix()),
			fmt.Sprintf("Catena-X Паспорт узла: %s (%s)", p.Name, p.CatenaID),
			"AAS_PASSPORT",
			p.OwnerNodeID,
			"CERN-OHL-S-v2",
			fmt.Sprintf("catena-x://passports/%s", p.ID),
		)
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		if err != nil {
			json.NewEncoder(w).Encode(map[string]interface{}{"status": "ERROR", "error": err.Error()})
			return
		}
		json.NewEncoder(w).Encode(map[string]interface{}{
			"status":   "OK",
			"passport": p.CatenaID,
			"tx_hash":  txHash,
			"message":  "Паспорт узла нотариально заверен в COL-A (СОЛА)",
		})
	}
	mux.HandleFunc("/api/v1/cola/certify-passport/", certifyHandler)
	mux.HandleFunc("/api/v1/erachain/certify-passport/", certifyHandler)

	// Состыковка с IOTA-SDK ERP (:8081)
	mux.HandleFunc("/api/v1/tb/iota-sync", func(w http.ResponseWriter, r *http.Request) {
		iotaURL := os.Getenv("M4_IOTA_URL")
		if iotaURL == "" {
			iotaURL = "http://127.0.0.1:8081"
		}
		resp, err := http.Get(iotaURL + "/api/v1/status")
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		if err != nil {
			json.NewEncoder(w).Encode(map[string]interface{}{
				"status":  "OFFLINE",
				"message": fmt.Sprintf("IOTA-SDK недоступен: %v", err),
			})
			return
		}
		defer resp.Body.Close()
		var iotaStatus map[string]interface{}
		_ = json.NewDecoder(resp.Body).Decode(&iotaStatus)
		json.NewEncoder(w).Encode(map[string]interface{}{
			"status":      "OK",
			"message":     "Симбиоз tb-core и IOTA-SDK активен",
			"iota_status": iotaStatus,
		})
	})

	server := &http.Server{
		Addr:         "0.0.0.0:" + port,
		Handler:      mux,
		ReadTimeout:  15 * time.Second,
		WriteTimeout: 15 * time.Second,
	}

	fmt.Printf("[tb-core] Сервис Матрёшка-4.0 слушает на 0.0.0.0:%s\n", port)
	if err := server.ListenAndServe(); err != nil && err != http.ErrServerClosed {
		log.Fatalf("Server failed: %v", err)
	}
}
