package main

// col_model.go — мост «COL (образный язык) <-> модели коллектива».
//
// Раньше COL-движок пытался строить схему запросом на обрезанный адрес
// "http://127.0.0", из-за чего всегда срабатывал семантический fallback.
// Теперь схему строит модель-советник (dept_06_advisor): кокон пробуждается
// через общий конвейер, после чего запрос идёт прямо в её llama-server.

import (
	"bytes"
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"time"
)

type deptLLMCfg struct {
	LLMPort    int    `json:"llm_port"`
	HTTPPort   int    `json:"http_port"`
	ModelAlias string `json:"model_alias"`
	ModelPath  string `json:"model_path"`
	AskTimeout int    `json:"ask_timeout_sec"`
}

func loadDeptLLMCfg(id string) deptLLMCfg {
	var c deptLLMCfg
	p := fmt.Sprintf(rootPath("depts/%s/configs/space_llm.json"), id)
	if b, err := os.ReadFile(p); err == nil {
		_ = json.Unmarshal(b, &c)
	}
	if c.LLMPort == 0 {
		c.LLMPort = 18306
	}
	if c.HTTPPort == 0 {
		c.HTTPPort = 8206
	}
	if c.ModelAlias == "" {
		c.ModelAlias = "local-model"
	}
	if c.AskTimeout <= 0 {
		c.AskTimeout = 150
	}
	return c
}

func httpHealthy(port int) bool {
	cl := &http.Client{Timeout: 1500 * time.Millisecond, Transport: &http.Transport{Proxy: nil}}
	resp, err := cl.Get(fmt.Sprintf("http://127.0.0.1:%d/health", port))
	if err != nil {
		return false
	}
	defer resp.Body.Close()
	return resp.StatusCode == 200
}

// colAskModel спрашивает модель-советник напрямую, предварительно пробудив
// её через штатный конвейер Оркестранта (одна модель в ОЗУ за раз).
func colAskModel(sys, user string, maxTok int) (string, error) {
	id := "dept_06_advisor"
	cfg := loadDeptLLMCfg(id)

	llmMarkBusy()
	defer llmMarkIdle(id)

	if !httpHealthy(cfg.LLMPort) {
		// поднимаем процесс кокона, затем будим модель дешёвым эндпоинтом.
		// Кокон поднимает HTTP-сервер не мгновенно — сначала ждём его порт,
		// иначе POST /api/space/wake бьёт в пустоту и модель остаётся спать.
		_ = ensureDeptUp(id)
		if cfg.HTTPPort > 0 {
			up := time.Now().Add(60 * time.Second)
			for !portOpen(cfg.HTTPPort) && time.Now().Before(up) {
				time.Sleep(400 * time.Millisecond)
			}
			wcl := &http.Client{Timeout: 150 * time.Second, Transport: &http.Transport{Proxy: nil}}
			for attempt := 0; attempt < 3; attempt++ {
				wresp, werr := wcl.Post(fmt.Sprintf("http://127.0.0.1:%d/api/space/wake", cfg.HTTPPort), "application/json", bytes.NewReader([]byte("{}")))
				if werr == nil {
					_ = wresp.Body.Close()
					break
				}
				time.Sleep(1500 * time.Millisecond)
			}
		}
	}
	deadline := time.Now().Add(110 * time.Second)
	for !httpHealthy(cfg.LLMPort) && time.Now().Before(deadline) {
		time.Sleep(700 * time.Millisecond)
	}
	if !httpHealthy(cfg.LLMPort) {
		return "", fmt.Errorf("модель советника :%d не поднялась", cfg.LLMPort)
	}

	pl, _ := json.Marshal(map[string]any{
		"model": cfg.ModelAlias,
		"messages": []map[string]string{
			{"role": "system", "content": sys},
			{"role": "user", "content": user},
		},
		"temperature": 0.2, "max_tokens": maxTok, "cache_prompt": true,
		// грамматика JSON на стороне llama-server: модель физически не может
		// выдать сломанный JSON (раньше теряла кавычки и ответ уходил в fallback).
		"response_format": map[string]any{"type": "json_object"},
	})
	cl := &http.Client{Timeout: 240 * time.Second, Transport: &http.Transport{Proxy: nil}}
	resp, err := cl.Post(fmt.Sprintf("http://127.0.0.1:%d/v1/chat/completions", cfg.LLMPort), "application/json", bytes.NewReader(pl))
	if err != nil {
		return "", err
	}
	defer resp.Body.Close()
	var out struct {
		Choices []struct {
			Message struct {
				Content string `json:"content"`
			} `json:"message"`
		} `json:"choices"`
	}
	if err := json.NewDecoder(resp.Body).Decode(&out); err != nil {
		return "", err
	}
	for _, c := range out.Choices {
		if c.Message.Content != "" {
			return c.Message.Content, nil
		}
	}
	return "", fmt.Errorf("пустой ответ модели")
}
