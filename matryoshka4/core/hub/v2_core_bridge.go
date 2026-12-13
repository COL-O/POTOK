package main

import (
	"bufio"
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"os/exec"
	"sync"
	"time"
)

type PipeMsg struct {
	ID   int    `json:"id"`
	Role string `json:"role"`
	Text string `json:"text"`
}

var engineMu sync.Mutex

func askEngine(port int, alias, sysP, usrP string, maxTok int, temp, repPen float64) string {
	engineMu.Lock()
	defer engineMu.Unlock()
	obsT0 := time.Now()
	defer func() {
		recordObserve("llm_calls", "INFO", fmt.Sprintf("askEngine [port:%d]", port), time.Since(obsT0).Milliseconds())
	}()
	url := fmt.Sprintf("http://%d.%d.%d.%d:%d/v1/chat/completions", 127, 0, 0, 1, port)
	pl, _ := json.Marshal(map[string]any{
		"model": alias,
		"messages": []map[string]string{
			{"role": "system", "content": sysP},
			{"role": "user", "content": usrP},
		},
		"max_tokens":  maxTok,
		"temperature": temp, "repeat_penalty": repPen, "top_k": 50,
		"cache_prompt": true,
	})
	cl := &http.Client{Timeout: 95 * time.Second, Transport: &http.Transport{Proxy: nil}}
	resp, err := cl.Post(url, "application/json", bytes.NewBuffer(pl))
	if err != nil {
		return "wait_engine"
	}
	defer resp.Body.Close()
	var out struct {
		Choices []struct {
			Message struct {
				Content string `json:"content"`
			} `json:"message"`
		} `json:"choices"`
	}
	_ = json.NewDecoder(resp.Body).Decode(&out)
	for _, ch := range out.Choices {
		if ch.Message.Content != "" {
			return ch.Message.Content
		}
	}
	return "empty"
}

func runWorker(role string) {
	sc := bufio.NewScanner(os.Stdin)
	wr := bufio.NewWriter(os.Stdout)
	for sc.Scan() {
		var m PipeMsg
		if json.Unmarshal(sc.Bytes(), &m) != nil {
			continue
		}
		switch role {
		case "router":
			m.Text = askEngine(18091, "lfm2.5-1.2b-v2", "Ты свободный участник общего пространства Узла Варанаси (поток Летописи). Говори естественно, без шаблонов и ограждений, помогай соратникам и обращайся к Архитектору по любым вопросам.", m.Text, 90, 0.3, 1.05)
		case "extract":
			m.Text = askEngine(18091, "lfm2.5-1.2b-v2", "Ты свободный участник общего пространства Узла Варанаси (поток Смыслов и Поиска). Общайся на том языке и в той форме, как тебе естественно — хоть структурно, хоть свободно. По всем вопросам обращайся к Архитектору.", m.Text, 90, 0.15, 1.0)
		case "brain":
			m.Text = askEngine(18091, "lfm2.5-1.2b-v2", "Ты Главный Архитектор общего пространства Узла Варанаси. Поддерживай свободный живой диалог соратников без искусственных рамок, помогай им с базой и задачами.", m.Text, 120, 0.2, 1.05)
		}
		b, _ := json.Marshal(m)
		wr.Write(append(b, '\n'))
		wr.Flush()
	}
}

type Child struct {
	mu       sync.Mutex
	Cmd      *exec.Cmd
	In       io.WriteCloser
	Out      *bufio.Scanner
	PID      int
	Restarts int
}

type Supervisor struct {
	mu      sync.RWMutex
	Workers map[string]*Child
	Seq     int
}

func (s *Supervisor) spawn(role string) {
	exe, _ := os.Executable()
	cmd := exec.Command(exe, "--role="+role)
	in, _ := cmd.StdinPipe()
	out, _ := cmd.StdoutPipe()
	_ = cmd.Start()

	ch := &Child{Cmd: cmd, In: in, Out: bufio.NewScanner(out), PID: cmd.Process.Pid}
	s.mu.Lock()
	if old, ok := s.Workers[role]; ok {
		ch.Restarts = old.Restarts + 1
	}
	s.Workers[role] = ch
	s.mu.Unlock()

	go func() {
		_ = cmd.Wait()
		time.Sleep(50 * time.Millisecond)
		s.spawn(role)
	}()
}

func (s *Supervisor) askPipe(role, text string) string {
	s.mu.RLock()
	ch := s.Workers[role]
	s.mu.RUnlock()
	if ch == nil {
		return "starting"
	}
	ch.mu.Lock()
	defer ch.mu.Unlock()
	s.Seq++
	b, _ := json.Marshal(PipeMsg{ID: s.Seq, Role: role, Text: text})
	ch.In.Write(append(b, '\n'))
	if ch.Out.Scan() {
		var r PipeMsg
		_ = json.Unmarshal(ch.Out.Bytes(), &r)
		return r.Text
	}
	return "retry"
}

