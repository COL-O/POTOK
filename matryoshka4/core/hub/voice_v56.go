package main

import (
	"bytes"; "encoding/base64"; "encoding/json"; "fmt"; "log"
	"math/rand"; "net/http"; "regexp"; "strings"; "sync"; "time"
)

var (
	vReCode = regexp.MustCompile("(?s)```.*?```|`[^`]+`|(?:/[a-zA-Z0-9_.-]+){2,}|<[^>]+>|[#_~\\[\\]{}|]+")
	vReRem  = regexp.MustCompile(`\*([^*]{1,40})\*|\(([^)]{1,40})\)`)
	vReSpc  = regexp.MustCompile(`\s+`)
	vReCaps = regexp.MustCompile(`\b[А-ЯЁ]{3,}\b`)
	vReSent = regexp.MustCompile(`([.!?]+)\s+`)
	vAbbr   = map[string]bool{"ИИ":true,"ОЗУ":true,"БД":true,"ПК":true,"РФ":true,"KAN":true,"SQL":true,"API":true,"TTS":true,"STT":true}
	vVoices = map[string]bool{"eugene":true,"aidar":true,"baya":true,"kseniya":true,"xenia":true}
)

type VoicePipe struct {
	mu    sync.Mutex
	cache map[string][]byte
	ready bool
}

// newVoicePipe — озвучка на чистом Go через HTTP Silero (:8701/v1/tts).
// Python-воркер больше не нужен: он падал на SSML (put_stress_homo).
func newVoicePipe() *VoicePipe {
	vp := &VoicePipe{cache: map[string][]byte{}}
	go func() {
		for i := 0; i < 20; i++ {
			if wav, err := vp.synthRaw("eugene", "Проверка голоса"); err == nil && len(wav) > 200 {
				vp.mu.Lock()
				vp.ready = true
				vp.mu.Unlock()
				log.Println("SILERO_V5_6_RU_HTTP_READY (:8701)")
				return
			}
			time.Sleep(3 * time.Second)
		}
		log.Println("SILERO_V5_6_RU_HTTP: Silero :8701 недоступен")
	}()
	return vp
}

var vReTag = regexp.MustCompile(`<[^>]+>`)

func vStripTags(s string) string {
	s = vReTag.ReplaceAllString(s, " ")
	s = strings.ReplaceAll(s, "**", "")
	for k, v := range map[string]string{"GoKAN": "Гоу-Кан", "ONNX": "ОННКС", "CPU": "ЦПУ", "JSON": "Джейсон", "LFM2.5": "Эл-Эф-Эм два и пять"} { s = strings.ReplaceAll(s, k, v) }
	s = strings.ReplaceAll(s, "*", "")
	return strings.TrimSpace(strings.Join(strings.Fields(s), " "))
}

func (vp *VoicePipe) synthRaw(spk, text string) ([]byte, error) {
	pl, _ := json.Marshal(map[string]string{"text": text, "speaker": spk})
	cl := &http.Client{Timeout: 120 * time.Second, Transport: &http.Transport{Proxy: nil}}
	resp, err := cl.Post("http://127.0.0.1:8701/v1/tts", "application/json", bytes.NewReader(pl))
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	if resp.StatusCode != 200 {
		return nil, fmt.Errorf("silero: %s", resp.Status)
	}
	buf := new(bytes.Buffer)
	if _, err := buf.ReadFrom(resp.Body); err != nil {
		return nil, err
	}
	return buf.Bytes(), nil
}

func (vp *VoicePipe) synth(spk string, sr int, ssml string) ([]byte, error) {
	vp.mu.Lock()
	ready := vp.ready
	vp.mu.Unlock()
	if !ready {
		return nil, fmt.Errorf("silero_v5_6_loading")
	}
	text := vStripTags(ssml)
	if text == "" {
		return nil, fmt.Errorf("empty_text")
	}
	k := spk + "|" + text
	vp.mu.Lock()
	if b, ok := vp.cache[k]; ok {
		vp.mu.Unlock()
		return b, nil
	}
	vp.mu.Unlock()
	wav, err := vp.synthRaw(spk, text)
	if err != nil {
		return nil, err
	}
	vp.mu.Lock()
	if len(vp.cache) > 200 {
		vp.cache = map[string][]byte{}
	}
	vp.cache[k] = wav
	vp.mu.Unlock()
	return wav, nil
}

func vSplitSents(raw, mode string) []string {
	t := vReCode.ReplaceAllString(raw, " ")
	t = vReRem.ReplaceAllStringFunc(t, func(m string) string {
		l := strings.ToLower(m)
		if strings.Contains(l, "вздох") || strings.Contains(l, "дума") { return " Хм... " }
		return " "
	})
	t = strings.TrimSpace(vReSpc.ReplaceAllString(t, " "))
	if len([]rune(t)) > 1200 { t = string([]rune(t)[:1200]) }
	if mode == "live" && len([]rune(t)) > 25 && rand.Float64() < 0.35 {
		op := []string{"Слушай, ", "Знаешь, ", "Смотри, "}[rand.Intn(3)]
		r := []rune(t); t = op + strings.ToLower(string(r)) + string(r[1:])
	}
	var out []string
	for _, l := range strings.Split(vReSent.ReplaceAllString(t, "$1\n"), "\n") {
		if s := strings.TrimSpace(strings.ReplaceAll(l, ":-)", "")); s != "" { out = append(out, s) }
	}
	return out
}

func vToSSML(s, mode string, rate float64) string {
	s = vReCaps.ReplaceAllStringFunc(s, func(w string) string {
		if vAbbr[w] { return w }; return "**" + strings.ToLower(w) + "**"
	})
	s = strings.ReplaceAll(s, "...", " <break time='400ms'/> ")
	if strings.HasSuffix(s, "?") && !strings.Contains(s, "*") {
		w := strings.Fields(strings.TrimSuffix(s, "?"))
		for i := range w { if len([]rune(w[i])) >= 4 { w[i] = "*" + w[i] + "*"; break } }
		s = strings.Join(w, " ") + "?"
	}
	if mode == "thoughtful" { return fmt.Sprintf("<speak><prosody pitch='low' rate='slow'>%s</prosody></speak>", s) }
	if rate < 0.92 { return fmt.Sprintf("<speak><prosody rate='slow'>%s</prosody></speak>", s) }
	if rate > 1.12 { return fmt.Sprintf("<speak><prosody rate='fast'>%s</prosody></speak>", s) }
	return "<speak>" + s + "</speak>"
}

func registerVoiceV56(mux *http.ServeMux) {
	mux.HandleFunc("OPTIONS /api/voice/stream", func(w http.ResponseWriter, r *http.Request) { w.Header().Set("Access-Control-Allow-Origin", "*"); w.Header().Set("Access-Control-Allow-Headers", "Content-Type"); w.WriteHeader(204) })
	vp := newVoicePipe()
	mux.HandleFunc("GET /api/voice/health", func(w http.ResponseWriter, r *http.Request) {
		vp.mu.Lock(); ok := vp.ready; vp.mu.Unlock()
		w.Header().Set("Access-Control-Allow-Origin", "*"); w.Header().Set("Access-Control-Allow-Headers", "Content-Type"); w.Header().Set("Content-Type", "application/json; charset=utf-8")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": ok, "model": "v5_6_ru", "voices": []string{"eugene", "aidar", "baya", "kseniya", "xenia"}})
	})
	mux.HandleFunc("POST /api/voice/stream", func(w http.ResponseWriter, r *http.Request) {
		var req struct {
			Text string `json:"text"`; Speaker string `json:"speaker"`; Mode string `json:"mode"`; Rate float64 `json:"rate"`
		}
		_ = json.NewDecoder(r.Body).Decode(&req)
		if !vVoices[req.Speaker] { req.Speaker = "eugene" }
		if req.Mode == "" { req.Mode = "live" }
		if req.Rate == 0 { req.Rate = 1.0 }
		w.Header().Set("Access-Control-Allow-Origin", "*"); w.Header().Set("Access-Control-Allow-Headers", "Content-Type"); w.Header().Set("Content-Type", "application/x-ndjson; charset=utf-8")
		fl, _ := w.(http.Flusher)
		for _, s := range vSplitSents(req.Text, req.Mode) {
			wav, err := vp.synth(req.Speaker, 48000, vToSSML(s, req.Mode, req.Rate))
			if err != nil { continue }
			ln, _ := json.Marshal(map[string]string{"wav_b64": base64.StdEncoding.EncodeToString(wav)})
			w.Write(append(ln, '\n')); if fl != nil { fl.Flush() }
		}
	})
}
