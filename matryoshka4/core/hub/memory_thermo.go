package main

import (
	"bytes"; "encoding/base64"; "encoding/json"; "fmt"; "io"; "net/http"; "time"
)

func runSurrealSQL(q string) string {
	u := fmt.Sprintf("http://%d.%d.%d.%d:%d/sql", 127, 0, 0, 1, 8097)
	req, err := http.NewRequest("POST", u, bytes.NewBufferString("USE NS amber DB society;\n"+q))
	if err != nil { return "" }
	auth := base64.StdEncoding.EncodeToString([]byte("root:LTuoQNAwyf8cQpXT11aS"))
	req.Header.Set("Accept", "application/json")
	req.Header.Set("Authorization", "Basic "+auth)
	cl := &http.Client{Timeout: 4 * time.Second}
	resp, err := cl.Do(req)
	if err != nil { return "" }
	defer resp.Body.Close()
	b, _ := io.ReadAll(resp.Body)
	return string(b)
}

func registerMemoryThermo(mux *http.ServeMux) {
	mux.HandleFunc("GET /api/memory/thermo", func(w http.ResponseWriter, r *http.Request) {
		spaceBoard.mu.RLock()
		hotCount := len(spaceBoard.History)
		spaceBoard.mu.RUnlock()
		warm := runSurrealSQL("SELECT id, speaker, thesis, temp, ->thought_edge.kind AS links FROM thought_node ORDER BY ts DESC LIMIT 8;")
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_, _ = w.Write([]byte(fmt.Sprintf(`{"ok":true,"hot_ram_items":%d,"warm_graph_raw":%s}`, hotCount, warm)))
	})

	mux.HandleFunc("POST /api/memory/cool", func(w http.ResponseWriter, r *http.Request) {
		spaceBoard.mu.Lock()
		items := make([]DigitalThought, len(spaceBoard.History))
		copy(items, spaceBoard.History)
		spaceBoard.History = nil
		spaceBoard.mu.Unlock()

		prevID := "thought_node:three_layers"
		for i, it := range items {
			nid := fmt.Sprintf("thought_node:n_%d_%d", time.Now().Unix(), i)
			q := fmt.Sprintf("UPSERT %s SET speaker=%q, thesis=%q, temp='warm', ts=time::now(); RELATE %s->thought_edge->%s SET kind='продолжает';",
				nid, it.SpeakerID, it.RawText, prevID, nid)
			runSurrealSQL(q)
			prevID = nid
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "cooled_to_graph": len(items)})
	})
}
