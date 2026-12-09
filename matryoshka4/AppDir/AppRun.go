package main

// AppRun — точка входа комплекса «МАТРЁШКА-4.0» внутри AppImage.
//
// Задача: из read-only образа (APPDIR) поднять весь комплекс, положив живые
// данные рядом с запущенным файлом (OWD), а не внутрь образа.
//
//	APPDIR  — каталог смонтированного AppImage (только чтение)
//	OWD     — каталог, откуда запущен AppImage (туда пишем данные)
//
// Оркестратор не дублирует логику запуска: он выставляет окружение и вызывает
// runtime/start-all.sh (единый сценарий для AppImage и обычного каталога),
// затем ждёт сигнала и аккуратно гасит службы через runtime/stop-all.sh.
import (
	"fmt"
	"os"
	"os/exec"
	"os/signal"
	"path/filepath"
	"syscall"
)

func main() {
	appDir := os.Getenv("APPDIR")
	if appDir == "" {
		if exe, err := os.Executable(); err == nil {
			appDir = filepath.Dir(exe)
		}
	}
	appDir, _ = filepath.Abs(appDir)

	owd := os.Getenv("OWD")
	if owd == "" {
		owd, _ = os.Getwd()
	}
	owd, _ = filepath.Abs(owd)

	dataDir := filepath.Join(owd, "matryoshka4_data")
	for _, d := range []string{dataDir, filepath.Join(dataDir, "logs"), filepath.Join(dataDir, "backups")} {
		if err := os.MkdirAll(d, 0o755); err != nil {
			fmt.Printf("[AppRun] не удалось создать %s: %v\n", d, err)
		}
	}

	env := map[string]string{
		"M4_ROOT": appDir,
		"M4_DATA": dataDir,
		"OWD":     owd,
		"APPDIR":  appDir,
		"HERE":    appDir,
	}
	for k, v := range env {
		os.Setenv(k, v)
	}

	fmt.Println("=== МАТРЁШКА 4.0 / ПОТОК ===")
	fmt.Printf("Образ:  %s\n", appDir)
	fmt.Printf("Данные: %s\n", dataDir)

	startScript := filepath.Join(appDir, "runtime", "start-all.sh")
	if _, err := os.Stat(startScript); err != nil {
		fmt.Printf("[AppRun] нет %s — образ собран неверно\n", startScript)
		os.Exit(1)
	}

	cmd := exec.Command("/bin/bash", startScript)
	cmd.Dir = appDir
	cmd.Env = os.Environ()
	cmd.Stdout = os.Stdout
	cmd.Stderr = os.Stderr
	if err := cmd.Run(); err != nil {
		fmt.Printf("[AppRun] запуск завершился с ошибкой: %v\n", err)
	}

	fmt.Println()
	fmt.Println("Точка входа:      http://localhost:8080/")
	fmt.Println("Хаб (единое окно): http://localhost:8200/")
	fmt.Println("tb-core API:      http://localhost:3300/api/v1/")
	fmt.Println("Анкеты ODK:       http://localhost:8383/")
	fmt.Println("Наблюдаемость:    http://localhost:5080/")
	fmt.Println()
	fmt.Println("Ctrl+C — остановить комплекс.")

	sigCh := make(chan os.Signal, 1)
	signal.Notify(sigCh, syscall.SIGINT, syscall.SIGTERM)
	<-sigCh
	fmt.Println("\n[AppRun] Остановка...")

	stopScript := filepath.Join(appDir, "runtime", "stop-all.sh")
	if _, err := os.Stat(stopScript); err == nil {
		stop := exec.Command("/bin/bash", stopScript)
		stop.Dir = appDir
		stop.Env = os.Environ()
		stop.Stdout = os.Stdout
		stop.Stderr = os.Stderr
		_ = stop.Run()
	}
	fmt.Println("[AppRun] Готово.")
}
