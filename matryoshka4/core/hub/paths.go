package main

import (
	"os"
	"path/filepath"
	"strings"
)

// Переносимые пути Матрёшки-4.0.
// Сборка может лежать где угодно: раскладка каталогов задаёт корень,
// переменные M4_ROOT / M4_HUB_DIR / M4_DEPTS_DIR переопределяют его.

func envOr(key, def string) string {
	if v := strings.TrimSpace(os.Getenv(key)); v != "" {
		return v
	}
	return def
}

// rootDir — корень сборки (каталог matryoshka4).
func rootDir() string {
	if v := os.Getenv("M4_ROOT"); v != "" {
		return v
	}
	if exe, err := os.Executable(); err == nil {
		dir := filepath.Dir(exe)
		// основной вариант: <root>/core/hub/<binary>
		if filepath.Base(filepath.Dir(dir)) == "core" {
			return filepath.Dir(filepath.Dir(dir))
		}
		// dist/<binary> или runtime/bin/<binary>
		for i := 0; i < 4; i++ {
			if _, err := os.Stat(filepath.Join(dir, "core", "hub", "hub.html")); err == nil {
				return dir
			}
			dir = filepath.Dir(dir)
		}
	}
	if wd, err := os.Getwd(); err == nil {
		d := wd
		for i := 0; i < 5; i++ {
			if _, err := os.Stat(filepath.Join(d, "core", "hub", "hub.html")); err == nil {
				return d
			}
			d = filepath.Dir(d)
		}
		return wd
	}
	return "."
}

// hubDir — каталог оркестранта (hub.html, configs, native_db, workshops).
func hubDir() string {
	if v := os.Getenv("M4_HUB_DIR"); v != "" {
		return v
	}
	if exe, err := os.Executable(); err == nil {
		dir := filepath.Dir(exe)
		if _, err := os.Stat(filepath.Join(dir, "hub.html")); err == nil {
			return dir
		}
	}
	return filepath.Join(rootDir(), "core", "hub")
}

// deptsDir — каталог десяти отделов.
func deptsDir() string {
	if v := os.Getenv("M4_DEPTS_DIR"); v != "" {
		return v
	}
	return filepath.Join(rootDir(), "core", "depts")
}

// dataDir — данные сборки (базы, загрузки, кэш).
func dataDir() string {
	if v := os.Getenv("M4_DATA"); v != "" {
		return v
	}
	return filepath.Join(rootDir(), "data")
}

// modelsDir — модели (Silero, переводчик, локальные LLM).
func modelsDir() string {
	if v := os.Getenv("M4_MODELS"); v != "" {
		return v
	}
	return filepath.Join(rootDir(), "models")
}

func hubPath(parts ...string) string {
	return filepath.Join(append([]string{hubDir()}, parts...)...)
}

func rootPath(parts ...string) string {
	return filepath.Join(append([]string{rootDir()}, parts...)...)
}
