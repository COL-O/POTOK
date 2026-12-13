package main

import (
	"encoding/json"
	"fmt"
	"os"
	"strconv"
	"strings"
	"time"

	"ergo.services/ergo/act"
	"ergo.services/ergo/app"
	"ergo.services/ergo/gen"
	"ergo.services/ergo/net/edf"
)

type ErgoHubCfg struct {
	NodeName           string   `json:"node_name"`
	Cookie             string   `json:"cookie"`
	HTTPPort           int      `json:"http_port"`
	ObserverPort       uint16   `json:"observer_port"`
	ShutdownTimeoutSec int      `json:"shutdown_timeout_sec"`
	MinFreeRamMB       int64    `json:"min_free_ram_mb"`
	LLMIdleSleepSec    int      `json:"llm_idle_sleep_sec"`
	AutostartDepts     []string `json:"autostart_depts"`
	V2BridgeURL        string   `json:"v2_bridge_url"`
	NatsURL            string   `json:"nats_url"`
	OpenObserveURL     string   `json:"openobserve_url"`
}

func loadErgoHubCfg() ErgoHubCfg {
	c := ErgoHubCfg{
		NodeName:           "matryoshka_v3_otp@localhost",
		Cookie:             "varanasi_matryoshka_v3_otp_2026",
		HTTPPort:           8200,
		ObserverPort:       9911,
		ShutdownTimeoutSec: 15,
		MinFreeRamMB:       1150,
		LLMIdleSleepSec:    90,
		V2BridgeURL:        fmt.Sprintf("http://%d.%d.%d.%d:%d", 127, 0, 0, 1, 8097),
	}
	if b, err := os.ReadFile(hubPath("configs", "ergo_hub.json")); err == nil {
		_ = json.Unmarshal(b, &c)
	}
	if v := os.Getenv("M4_PORT_HUB"); v != "" {
		if n, err := strconv.Atoi(v); err == nil && n > 0 {
			c.HTTPPort = n
		}
	}
	if v := os.Getenv("M4_PORT_OBSERVER"); v != "" {
		if n, err := strconv.Atoi(v); err == nil && n > 0 {
			c.ObserverPort = uint16(n)
		}
	}
	if c.ObserverPort == 0 {
		c.ObserverPort = 9911
	}
	return c
}

type MsgStart struct{ ID string }
type MsgStop struct{ ID string }
type MsgSleepAll struct{ Reason string }
type MsgRAMCheck struct{}

func registerEDFTypes() {
	_ = edf.RegisterTypeOf(MsgStart{})
	_ = edf.RegisterTypeOf(MsgStop{})
	_ = edf.RegisterTypeOf(MsgSleepAll{})
	_ = edf.RegisterTypeOf(MsgRAMCheck{})
}

type DeptActor struct {
	act.Actor
	deptID string
}

func (d *DeptActor) Init(args ...any) error {
	if len(args) > 0 {
		d.deptID = fmt.Sprintf("%v", args[0])
	}
	return nil
}

func (d *DeptActor) HandleMessage(from gen.PID, message any) error {
	switch m := message.(type) {
	case MsgStart:
		d.Log().Info("Запуск отдела %s", m.ID)
		_ = startDeptProc(m.ID)
	case MsgStop:
		d.Log().Info("Остановка отдела %s", m.ID)
		stopDeptProc(m.ID)
	}
	return nil
}

func (d *DeptActor) HandleInspect(from gen.PID, item ...string) map[string]string {
	hubMu.RLock()
	st := deptStates[d.deptID]
	hubMu.RUnlock()
	if st == nil {
		return map[string]string{"dept": d.deptID, "status": "unknown"}
	}
	return map[string]string{
		"dept":      st.Spec.ID,
		"http_port": fmt.Sprintf("%d", st.Spec.HTTPPort),
		"llm_port":  fmt.Sprintf("%d", st.Spec.LLMPort),
		"model":     st.Spec.ModelFile,
		"running":   fmt.Sprintf("%v", st.Running),
		"pid":       fmt.Sprintf("%d", st.PID),
		"last_ms":   fmt.Sprintf("%d", st.LastMs),
	}
}

type MemoryArbiterActor struct {
	act.Actor
	sleepCount int
}

func (m *MemoryArbiterActor) Init(args ...any) error {
	_, _ = m.SendAfter(m.PID(), MsgRAMCheck{}, 15*time.Second)
	return nil
}

func (m *MemoryArbiterActor) HandleMessage(from gen.PID, message any) error {
	switch msg := message.(type) {
	case MsgRAMCheck:
		cfg := loadErgoHubCfg()
		// Идёт запрос в модель — санитар молчит: иначе он убьёт генерацию.
		if llmBusyCount() > 0 {
			_, _ = m.SendAfter(m.PID(), MsgRAMCheck{}, 15*time.Second)
			return nil
		}
		hubMu.RLock()
		idle := !lastLLMAt.IsZero() && time.Since(lastLLMAt) > time.Duration(cfg.LLMIdleSleepSec)*time.Second
		hubMu.RUnlock()
		avail := getAvailMemMB()
		if avail > 0 && avail < cfg.MinFreeRamMB {
			// Мало ОЗУ: усыпляем только давно простаивающие модели.
			if k := sleepIdleLLMs(15); len(k) > 0 {
				m.Log().Info("Мало ОЗУ (%d МБ) — усыплены: %s", avail, strings.Join(k, ", "))
				m.sleepCount++
			}
		} else if idle {
			if k := sleepIdleLLMs(cfg.LLMIdleSleepSec); len(k) > 0 {
				m.Log().Info("Простой — усыплены: %s", strings.Join(k, ", "))
				m.sleepCount++
			}
		}
		_, _ = m.SendAfter(m.PID(), MsgRAMCheck{}, 15*time.Second)
	case MsgSleepAll:
		if llmBusyCount() > 0 {
			m.Log().Info("Сон всех LLM отложен: идёт запрос (%s)", msg.Reason)
		} else {
			m.Log().Info("Принудительный сон всех LLM: %s", msg.Reason)
			sleepV3LLMs()
			m.sleepCount++
		}
	}
	return nil
}

func (m *MemoryArbiterActor) HandleInspect(from gen.PID, item ...string) map[string]string {
	return map[string]string{
		"avail_ram_mb": fmt.Sprintf("%d", getAvailMemMB()),
		"sleep_cycles": fmt.Sprintf("%d", m.sleepCount),
	}
}

type MatryoshkaSup struct{ act.Supervisor }

func (s *MatryoshkaSup) Init(args ...any) (act.SupervisorSpec, error) {
	children := make([]act.SupervisorChildSpec, 0, len(allDepts)+1)
	children = append(children, act.SupervisorChildSpec{
		Name:    gen.Atom("memory_arbiter"),
		Factory: func() gen.ProcessBehavior { return &MemoryArbiterActor{} },
	})
	for _, d := range allDepts {
		spec := d
		children = append(children, act.SupervisorChildSpec{
			Name:    gen.Atom(spec.ID),
			Factory: func() gen.ProcessBehavior { return &DeptActor{} },
			Args:    []any{spec.ID},
		})
	}
	return act.SupervisorSpec{
		Type:     act.SupervisorTypeOneForOne,
		Children: children,
		Restart: act.SupervisorRestart{
			Strategy:  act.SupervisorStrategyPermanent,
			Intensity: 5,
			Period:    10,
		},
	}, nil
}

type MatryoshkaV3App struct {
	app.Application
}

func (a *MatryoshkaV3App) Load(args ...any) (gen.ApplicationSpec, error) {
	return gen.ApplicationSpec{
		Name:        gen.Atom("matryoshka_v3_app"),
		Description: "Главный Оркестрант Узла Варанаси — Матрёшка v3 (1 + 10)",
		Version:     gen.Version{Name: "3.3.0", Release: "varanasi-v3", License: "MIT"},
		Mode:        gen.ApplicationModePermanent,
		Group: []gen.ApplicationMemberSpec{
			{
				Name:    gen.Atom("matryoshka_v3_sup"),
				Factory: func() gen.ProcessBehavior { return &MatryoshkaSup{} },
			},
		},
	}, nil
}

func (a *MatryoshkaV3App) Start(ref gen.Ref, mode gen.ApplicationMode) {
	cfg := loadErgoHubCfg()
	for _, id := range cfg.AutostartDepts {
		_ = startDeptProc(id)
	}
	recordObserve("traces", "INFO", fmt.Sprintf("OTP-Приложение matryoshka_v3_app запущено (Permanent, ref=%v)", ref), 1)
}

func (a *MatryoshkaV3App) Terminate(reason error) {
	sleepV3LLMs()
	for _, d := range allDepts {
		stopDeptProc(d.ID)
	}
	recordObserve("traces", "INFO", fmt.Sprintf("OTP-Приложение matryoshka_v3_app корректно остановлено: %v", reason), 1)
}
