package main

// kan_wave.go — живая сеть GoKAN слушает поток событий организма.
//
// Пользователь описал это так: 40 000 моделей состыкованы, вживлены в общие
// базы, висят на графах и образуют живую сеть общего пространства. Она слушает
// потоки, отвечает на волну запроса и подсвечивает ответ по смыслу вместе с
// двумя нейросетями-толмачами (rubert-mini-frida, rubert-tiny-turbo).
//
// Здесь это не метафора, а код: каждое событие шины превращается в текст,
// текст — в 4D-координату через 312D-эмбеддинги толмачей, координата выбирает
// KAN-узел и ближайшую колонию смысла. Колония получает импульс (Population++),
// а для смысловых запросов запускается волна SpreadActivation по графу знаний.
// Подсветка уходит в payload события полем "kan", поэтому её видит и SSE-поток,
// и интерфейс, и любая копия организма.

import (
	"encoding/json"
	"strings"
	"sync/atomic"
)

var kanWavesTotal int64

// payloadText достаёт из payload читаемый текст для смысловой волны.
func payloadText(p any) string {
	switch v := p.(type) {
	case nil:
		return ""
	case string:
		return v
	default:
		if b, err := json.Marshal(v); err == nil {
			return string(b)
		}
	}
	return ""
}

// kanWaveForText считает волну по тексту события: координата, KAN-узел,
// колония смысла и (для смысловых тем) активация по графу знаний.
func kanWaveForText(topic, text string) map[string]any {
	full := strings.TrimSpace(topic + " " + text)
	if full == "" {
		return nil
	}
	if len([]rune(full)) > 400 {
		full = string([]rune(full)[:400])
	}
	c := compute4DCoord(full)

	kanSpace.mu.RLock()
	n := len(kanSpace.colonies)
	kanSpace.mu.RUnlock()

	res := map[string]any{
		"kan_node": c.KanNode, "zone": c.Zone, "radius": c.R,
		"x": c.X, "y": c.Y, "z": c.Z, "source": c.Source,
	}
	if n > 0 {
		idx := c.KanNode % n
		kanSpace.mu.Lock()
		if idx < len(kanSpace.colonies) {
			kanSpace.colonies[idx].Population++
			res["colony"] = kanSpace.colonies[idx].Object
			res["colony_id"] = kanSpace.colonies[idx].ID
			res["colony_pop"] = kanSpace.colonies[idx].Population
		}
		kanSpace.mu.Unlock()
	}

	// Волна по графу знаний — только для смысловых тем, чтобы не грузить CPU
	// на каждом служебном heartbeat.
	if isSemanticTopic(topic) && coreDB != nil {
		res["spread"] = len(coreDB.SpreadActivation(full, false))
	}
	atomic.AddInt64(&kanWavesTotal, 1)
	return res
}

func isSemanticTopic(topic string) bool {
	for _, p := range []string{"dept.ask", "dept.reply", "col.", "team.", "ura.", "ask", "question"} {
		if strings.Contains(topic, p) {
			return true
		}
	}
	return false
}

// attachKanWave вкладывает подсветку в payload, не теряя исходные данные.
func attachKanWave(payload any, wave map[string]any) any {
	if wave == nil {
		return payload
	}
	if m, ok := payload.(map[string]any); ok {
		cp := make(map[string]any, len(m)+1)
		for k, v := range m {
			cp[k] = v
		}
		if _, exists := cp["kan"]; !exists {
			cp["kan"] = wave
		}
		return cp
	}
	return map[string]any{"value": payload, "kan": wave}
}

func kanWavesCount() int64 { return atomic.LoadInt64(&kanWavesTotal) }
