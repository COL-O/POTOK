// Package main — main.go: Исполняемый сервис IOTA-SDK в комплексе Матрёшка 4.0 / POTOK.
// Запускается на порту :8081 (и через единый шлюз Caddy /iota/).
// Поддерживает как роль центрального хаба (MASTER_HUB), так и отпочковавшегося
// автономного устройства (EDGE_DEVICE: ЧПУ станок, цеховой планшет, контроллер трактора).
package main

import (
	"context"
	"flag"
	"fmt"
	"log"
	"net/http"
	"os"
	"os/signal"
	"path/filepath"
	"strconv"
	"syscall"
	"time"
)

func main() {
	defaultPort := 8081
	if envPort := os.Getenv("M4_PORT_IOTA"); envPort != "" {
		if p, err := strconv.Atoi(envPort); err == nil {
			defaultPort = p
		}
	} else if envPort := os.Getenv("PORT"); envPort != "" {
		if p, err := strconv.Atoi(envPort); err == nil {
			defaultPort = p
		}
	}

	port := flag.Int("port", defaultPort, "Порт HTTP REST API и веб-интерфейса IOTA-SDK (:8081)")
	dataDir := flag.String("data", "", "Каталог хранения состояния (по умолчанию matryoshka4/data/iota)")
	modeStr := flag.String("mode", "MASTER_HUB", "Режим работы узла: MASTER_HUB или EDGE_DEVICE")
	deviceName := flag.String("device", "master-plant-hub", "Имя устройства / цехового терминала")
	devTypeStr := flag.String("device-type", "ASSEMBLY_TERMINAL", "Тип устройства: CNC_MACHINE, ASSEMBLY_TERMINAL, FIELD_TRACTOR, WORKSHOP_PI")
	colaURL := flag.String("cola", "http://127.0.0.1:9067", "URL узла COL-A (СОЛА)")
	flag.Parse()

	// Переопределение через переменные окружения
	if envCola := os.Getenv("COLA_URL"); envCola != "" {
		*colaURL = envCola
	}
	if envMode := os.Getenv("BUDDING_MODE"); envMode != "" {
		*modeStr = envMode
	}

	mode := BuddingModeMasterHub
	if *modeStr == "EDGE_DEVICE" || *modeStr == "EDGE" {
		mode = BuddingModeEdge
	}

	deviceType := DeviceTerminal
	switch *devTypeStr {
	case "CNC_MACHINE":
		deviceType = DeviceCNC
	case "FIELD_TRACTOR":
		deviceType = DeviceField
	case "WORKSHOP_PI":
		deviceType = DeviceWorkshopPi
	}

	if *dataDir == "" {
		cwd, _ := os.Getwd()
		*dataDir = filepath.Join(cwd, "matryoshka4", "data", "iota")
		if _, err := os.Stat(*dataDir); os.IsNotExist(err) {
			*dataDir = "/tmp/iota_data"
		}
	}

	log.Printf("===========================================================================")
	log.Printf("  📦 IOTA-SDK ERP // СУВЕРЕННОЕ УПРАВЛЕНИЕ ПРОИЗВОДСТВОМ И СИМБИОЗ С COL-A")
	log.Printf("  Режим: %s | Устройство: %s (%s) | Порт: :%d", mode, *deviceName, deviceType, *port)
	log.Printf("  Каталог данных: %s", *dataDir)
	log.Printf("  Состыковка с COL-A (СОЛА): %s", *colaURL)
	log.Printf("===========================================================================")

	// 1. Инициализация постоянного хранилища
	store, err := NewStore(*dataDir, mode, *deviceName, deviceType)
	if err != nil {
		log.Fatalf("[IOTA Fatal] Ошибка инициализации хранилища: %v", err)
	}

	// 2. Инициализация модуля симбиоза с COL-A
	colaSymbiosis := NewColaSymbiosis(*colaURL, store)

	// 3. Инициализация движка отпочковывания
	buddingEngine := NewBuddingEngine(store)

	// 4. Регистрация маршрутов
	mux := http.NewServeMux()
	api := NewAPI(store, colaSymbiosis, buddingEngine)
	api.RegisterRoutes(mux)

	web := NewWebHandler(store, colaSymbiosis, buddingEngine)
	web.RegisterRoutes(mux)

	server := &http.Server{
		Addr:         fmt.Sprintf("0.0.0.0:%d", *port),
		Handler:      mux,
		ReadTimeout:  15 * time.Second,
		WriteTimeout: 15 * time.Second,
	}

	// Запуск HTTP-сервера
	go func() {
		log.Printf("[IOTA-SDK] HTTP API и Веб-интерфейс запущены на http://0.0.0.0:%d", *port)
		if err := server.ListenAndServe(); err != nil && err != http.ErrServerClosed {
			log.Fatalf("[IOTA-SDK Fatal] Ошибка запуска сервера: %v", err)
		}
	}()

	// Проверка состыковки с COL-A (СОЛА) в фоновом режиме
	go func() {
		time.Sleep(1 * time.Second)
		status := colaSymbiosis.GetStatus()
		if status.Connected {
			log.Printf("[IOTA-COL-A Симбиоз] Успешная связь с доверенным реестром COL-A! Высота: #%d, Адрес узла: %s",
				status.BlockHeight, status.NodeAddress)
		} else {
			log.Printf("[IOTA-COL-A Симбиоз] Режим суверенной автономии: узел COL-A временно недоступен или работает локально.")
		}
	}()

	// Graceful shutdown
	sigChan := make(chan os.Signal, 1)
	signal.Notify(sigChan, os.Interrupt, syscall.SIGTERM)
	<-sigChan

	log.Printf("[IOTA-SDK] Остановка сервиса...")
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	_ = server.Shutdown(ctx)
	log.Printf("[IOTA-SDK] Сервис остановлен корректно.")
}
