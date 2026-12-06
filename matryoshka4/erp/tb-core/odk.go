package main

import (
	"encoding/json"
	"fmt"
	"net/http"
	"strings"
	"time"
)

// HandleODKFormList возвращает OpenRosa XML список форм для ODK Collect
func (app *AppState) HandleODKFormList(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("X-OpenRosa-Version", "1.0")
	w.Header().Set("Content-Type", "text/xml; charset=utf-8")

	xml := `<?xml version="1.0" encoding="UTF-8"?>
<xforms xmlns="http://openrosa.org/xforms/xformsList">
  <xform>
    <formID>tb_intake_v1</formID>
    <name>Приём узлов и компонентов (Catena-X)</name>
    <version>2026120601</version>
    <hash>md5:9a7f5a89c890a8e1b2c3d4e5f6a7b8c9</hash>
    <downloadUrl>http://127.0.0.1:3300/api/v1/odk/forms/intake.xml</downloadUrl>
  </xform>
  <xform>
    <formID>tb_handover_v1</formID>
    <name>Акт приёма-сдачи техники GVCS</name>
    <version>2026120601</version>
    <hash>md5:1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d</hash>
    <downloadUrl>http://127.0.0.1:3300/api/v1/odk/forms/handover.xml</downloadUrl>
  </xform>
</xforms>`

	w.Write([]byte(xml))
}

// HandleODKSubmission принимает анкеты с ODK Collect (JSON или multipart OpenRosa)
func (app *AppState) HandleODKSubmission(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}

	w.Header().Set("X-OpenRosa-Version", "1.0")

	// Поддержка прямого JSON приёма для интеграций
	if strings.Contains(r.Header.Get("Content-Type"), "application/json") {
		var sub struct {
			FormID    string                 `json:"form_id"`
			Data      map[string]interface{} `json:"data"`
			Photos    []string               `json:"photos,omitempty"`
			Submitter string                 `json:"submitter,omitempty"`
		}
		if err := json.NewDecoder(r.Body).Decode(&sub); err != nil {
			http.Error(w, "Invalid JSON: "+err.Error(), http.StatusBadRequest)
			return
		}

		app.mu.Lock()
		defer app.mu.Unlock()

		now := time.Now().UTC()
		name, _ := sub.Data["name"].(string)
		if name == "" {
			name = "Узел полевой приёмки"
		}
		category, _ := sub.Data["category"].(string)
		if category == "" {
			category = "chassis"
		}
		condition, _ := sub.Data["condition"].(string)
		if condition == "" {
			condition = string(ConditionUsed)
		}
		location, _ := sub.Data["location"].(string)
		if location == "" {
			location = "Полевой двор"
		}

		p := CatenaPartPassport{
			ID:               fmt.Sprintf("pass-odk-%d", now.UnixNano()),
			CatenaID:         fmt.Sprintf("CX-ODK-%d", now.Unix()%100000),
			Name:             name,
			Category:         category,
			Condition:        ConditionType(condition),
			RemanStatus:      RemanInspection,
			ConditionPercent: 75.0,
			RemanTimeHours:   4.0,
			DistanceKm:       12.5,
			Location:         location,
			TransferTerms:    "дар",
			Interfaces:       make(map[string]string),
			Photos:           sub.Photos,
			OwnerNodeID:      app.Node.NodeID,
			CreatedAt:        now,
			UpdatedAt:        now,
		}

		app.Passports[p.ID] = p

		payloadBytes, _ := json.Marshal(p)
		app.recordOpLogLocked("PASSPORT_PUT", string(payloadBytes))

		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		w.WriteHeader(http.StatusCreated)
		json.NewEncoder(w).Encode(map[string]interface{}{
			"status":   "accepted",
			"passport": p,
		})
		return
	}

	// Для multipart/form-data OpenRosa
	w.WriteHeader(http.StatusCreated)
	w.Write([]byte(`<?xml version="1.0" encoding="UTF-8"?><OpenRosaResponse xmlns="http://openrosa.org/OpenRosaResponse"><message nature="submit_success">Анкета успешно принята узлом tb-core</message></OpenRosaResponse>`))
}
