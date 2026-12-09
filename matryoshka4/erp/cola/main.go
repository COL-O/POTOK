// Package main — main.go: Исполняемый сервис доверенного блокчейн-реестра COL-A (СОЛА) на Go (:9067).
package main

import (
	"flag"
	"fmt"
	"log"
	"net/http"
	"os"
	"os/signal"
	"path/filepath"
	"syscall"
)

func main() {
	nodeNum := flag.Int("node", 0, "Номер узла: 0 — Стартовая Мастер-нода (Генезис), 1..N — ведомые узлы")
	port := flag.Int("port", 9067, "Порт HTTP REST API и веб-панели (канон COL-A)")
	p2pPort := flag.Int("p2p", 9066, "Порт P2P протокола синхронизации")
	dataDir := flag.String("data", "", "Каталог хранения блокчейна")
	peerURL := flag.String("peer", "", "Адрес стартового узла для подключения (e.g. http://127.0.0.1:9067)")
	flag.Parse()

	// Определение каталога данных по умолчанию
	if *dataDir == "" {
		cwd, _ := os.Getwd()
		*dataDir = filepath.Join(cwd, "matryoshka4", "data", "cola")
		if _, err := os.Stat(*dataDir); os.IsNotExist(err) {
			*dataDir = filepath.Join(cwd, "matryoshka4", "data", "erachain")
		}
		if _, err := os.Stat(*dataDir); os.IsNotExist(err) {
			*dataDir = "/tmp/cola_data"
		}
	}

	// 1. Инициализация ключевой пары узла
	seed := []byte(fmt.Sprintf("POTOK-COLA-NODE-%d-MASTER-SEED", *nodeNum))
	keyPair := KeyPairFromSeed(seed)

	log.Printf("===========================================================================")
	log.Printf("  🏛️ COL-A (СОЛА) // НЕЗАВИСИМЫЙ ДОВЕРЕННЫЙ РЕЕСТР ВКЛАДА И АВТОРСТВА      ")
	log.Printf("  Узел: #%d (%s) | Порт API: :%d | P2P: :%d", *nodeNum, keyPair.Address, *port, *p2pPort)
	log.Printf("  Каталог данных: %s", *dataDir)
	log.Printf("===========================================================================")

	// 2. Инициализация реестра
	ledger, err := NewColaLedger(*dataDir, keyPair)
	if err != nil {
		log.Fatalf("Ошибка инициализации реестра COL-A: %v", err)
	}

	// 3. Запуск узла
	node := NewColaNode(*nodeNum, keyPair, ledger)
	node.Start()

	// 4. Подключение к стартовому пиру при наличии
	if *peerURL != "" {
		log.Printf("Подключение к стартовому узлу: %s", *peerURL)
		_ = node.AddPeer(*peerURL)
	}

	// 5. Запуск HTTP REST API сервера и шлюза Межобщинной Федерации (IBC-Lite)
	fedConfig := FederationConfig{
		CommunityID:             "comm-varanasi-potok",
		AutoAcceptTrustedOrders: true,
		MaxUnsettledLaborHours:  250.0,
		AllowCrossCommunityAuth: true,
	}
	fedEngine := NewFederationEngine(fedConfig, keyPair, ledger)
	api := NewColaAPI(node, fedEngine)
	mux := http.NewServeMux()
	api.RegisterRoutes(mux)

	server := &http.Server{
		Addr:    fmt.Sprintf("0.0.0.0:%d", *port),
		Handler: mux,
	}

	go func() {
		log.Printf("[COL-A API] HTTP REST API и Web Dashboard запущены на http://0.0.0.0:%d", *port)
		if err := server.ListenAndServe(); err != nil && err != http.ErrServerClosed {
			log.Fatalf("HTTP server error: %v", err)
		}
	}()

	// Ожидание сигналов завершения
	sigChan := make(chan os.Signal, 1)
	signal.Notify(sigChan, syscall.SIGINT, syscall.SIGTERM)
	<-sigChan

	log.Printf("[COL-A] Завершение работы узла #%d...", *nodeNum)
	node.Stop()
	_ = server.Close()
	log.Printf("[COL-A] Узел остановлен корректно.")
}
