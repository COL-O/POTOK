package main

import (
	"bytes"; "encoding/base64"; "encoding/json"; "fmt"; "io"; "net/http"; "strings"; "time"
)

func registerSpaceFlush(mux *http.ServeMux) {
	mux.HandleFunc("POST /api/space/flush", func(w http.ResponseWriter, r *http.Request) {
		spaceBoard.mu.Lock()
		items := make([]DigitalThought, len(spaceBoard.History))
		copy(items, spaceBoard.History)
		spaceBoard.History = nil
		spaceBoard.mu.Unlock()

		if len(items) > 0 {
			var sb strings.Builder
			for _, it := range items {
				sb.WriteString(fmt.Sprintf("[%s • %s]: %s\n", it.Timestamp, it.SpeakerID, it.RawText))
			}
			u := fmt.Sprintf("http://%d.%d.%d.%d:%d/sql", 127, 0, 0, 1, 8097)
			q := fmt.Sprintf("USE NS amber DB society; CREATE wisdom_library SET title=%q, content=%q, source='Цифровая Доска Go-пространства', ts=time::now();",
				"Сводка цифровой доски ("+time.Now().Format("15:04")+")", sb.String())
			req, _ := http.NewRequest("POST", u, bytes.NewBufferString(q))
			auth := base64.StdEncoding.EncodeToString([]byte("root:LTuoQNAwyf8cQpXT11aS"))
			req.Header.Set("Accept", "application/json")
			req.Header.Set("Authorization", "Basic "+auth)
			cl := &http.Client{Timeout: 4 * time.Second}
			if resp, err := cl.Do(req); err == nil {
				_, _ = io.Copy(io.Discard, resp.Body); resp.Body.Close()
			}
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "saved": len(items)})
	})
}
