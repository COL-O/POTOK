package main

import (
	"archive/zip"
	"bytes"
	"crypto/ed25519"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"time"
)

// recordOpLogLocked записывает операцию с инкрементом Lamport часов и подписью
func (app *AppState) recordOpLogLocked(opType, payload string) {
	app.LamportClock++
	entry := OpLogEntry{
		ID:        fmt.Sprintf("op-%s-%d", app.Node.NodeID, app.LamportClock),
		NodeID:    app.Node.NodeID,
		Lamport:   app.LamportClock,
		Timestamp: time.Now().UTC(),
		OpType:    opType,
		Payload:   payload,
	}

	// Подпись Ed25519
	dataToSign := []byte(fmt.Sprintf("%s|%s|%d|%s", entry.ID, entry.OpType, entry.Lamport, entry.Payload))
	sig := ed25519.Sign(app.Node.PrivateKey, dataToSign)
	entry.Signature = hex.EncodeToString(sig)

	app.OpLog = append(app.OpLog, entry)
}

// HandleFederationHello обрабатывает рукопожатие узлов
func (app *AppState) HandleFederationHello(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}

	var peer NodeIdentity
	if err := json.NewDecoder(r.Body).Decode(&peer); err != nil {
		http.Error(w, "Invalid JSON: "+err.Error(), http.StatusBadRequest)
		return
	}

	app.mu.Lock()
	defer app.mu.Unlock()

	if peer.NodeID != "" && peer.NodeID != app.Node.NodeID {
		peer.TrustLevel = "INVITED"
		app.Peers[peer.NodeID] = peer
	}

	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	json.NewEncoder(w).Encode(map[string]interface{}{
		"status":        "ok",
		"my_node":       app.Node,
		"lamport_clock": app.LamportClock,
	})
}

// HandleFederationSync отдаёт или принимает op-log
func (app *AppState) HandleFederationSync(w http.ResponseWriter, r *http.Request) {
	switch r.Method {
	case http.MethodGet:
		app.mu.RLock()
		defer app.mu.RUnlock()

		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		json.NewEncoder(w).Encode(map[string]interface{}{
			"node_id": app.Node.NodeID,
			"op_log":  app.OpLog,
			"count":   len(app.OpLog),
		})

	case http.MethodPost:
		var batch struct {
			NodeID  string       `json:"node_id"`
			Entries []OpLogEntry `json:"entries"`
		}
		if err := json.NewDecoder(r.Body).Decode(&batch); err != nil {
			http.Error(w, "Invalid JSON: "+err.Error(), http.StatusBadRequest)
			return
		}

		app.mu.Lock()
		defer app.mu.Unlock()

		appliedCount := 0
		for _, e := range batch.Entries {
			if app.applyOpEntryLocked(e) {
				appliedCount++
			}
		}

		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		json.NewEncoder(w).Encode(map[string]interface{}{
			"status":  "success",
			"applied": appliedCount,
		})

	default:
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
	}
}

// applyOpEntryLocked применяет операцию из внешнего журнала
func (app *AppState) applyOpEntryLocked(e OpLogEntry) bool {
	// Если операция уже есть
	for _, cur := range app.OpLog {
		if cur.ID == e.ID {
			return false
		}
	}

	// Проверяем Lamport clock
	if e.Lamport > app.LamportClock {
		app.LamportClock = e.Lamport
	}

	switch e.OpType {
	case "PASSPORT_PUT":
		var p CatenaPartPassport
		if err := json.Unmarshal([]byte(e.Payload), &p); err == nil {
			existing, exists := app.Passports[p.ID]
			// LWW (Last-Write-Wins)
			if !exists || p.UpdatedAt.After(existing.UpdatedAt) {
				app.Passports[p.ID] = p
			}
		}
	case "LETS_TX":
		var tx LETSTransaction
		if err := json.Unmarshal([]byte(e.Payload), &tx); err == nil {
			s, ok1 := app.Members[tx.SenderID]
			r, ok2 := app.Members[tx.RecvID]
			if ok1 && ok2 {
				s.LETSBalance -= tx.Amount
				r.LETSBalance += tx.Amount
				app.LETSTxLog = append(app.LETSTxLog, tx)
			}
		}
	case "RESERVATION":
		var res TractorReservation
		if err := json.Unmarshal([]byte(e.Payload), &res); err == nil {
			if _, exists := app.Reservations[res.ReservationID]; !exists {
				app.Reservations[res.ReservationID] = res
				app.RepairFundH += res.RepairFundDed
			}
		}
	}

	app.OpLog = append(app.OpLog, e)
	return true
}

// HandleUSBExport генерирует ZIP-архив с op-log и SHA-256 контрольной суммой
func (app *AppState) HandleUSBExport(w http.ResponseWriter, r *http.Request) {
	app.mu.RLock()
	defer app.mu.RUnlock()

	dataBytes, _ := json.MarshalIndent(app.OpLog, "", "  ")
	sum := sha256.Sum256(dataBytes)
	checksum := hex.EncodeToString(sum[:])

	var buf bytes.Buffer
	zw := zip.NewWriter(&buf)

	// Файл op-log.json
	fLog, _ := zw.Create("op-log.json")
	fLog.Write(dataBytes)

	// Файл manifest.json
	manifest := map[string]interface{}{
		"node_id":   app.Node.NodeID,
		"exported":  time.Now().UTC(),
		"count":     len(app.OpLog),
		"sha256":    checksum,
		"schema_v":  "4.0",
		"generator": "tb-core",
	}
	maniBytes, _ := json.MarshalIndent(manifest, "", "  ")
	fMani, _ := zw.Create("manifest.json")
	fMani.Write(maniBytes)

	zw.Close()

	w.Header().Set("Content-Type", "application/zip")
	w.Header().Set("Content-Disposition", fmt.Sprintf("attachment; filename=\"tb_sync_%s.zip\"", app.Node.NodeID))
	w.Write(buf.Bytes())
}

// HandleUSBImport принимает ZIP-архив, сверяет SHA-256 и вливает операции
func (app *AppState) HandleUSBImport(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}

	bodyBytes, err := io.ReadAll(r.Body)
	if err != nil || len(bodyBytes) == 0 {
		http.Error(w, "Empty body", http.StatusBadRequest)
		return
	}

	zr, err := zip.NewReader(bytes.NewReader(bodyBytes), int64(len(bodyBytes)))
	if err != nil {
		http.Error(w, "Invalid ZIP archive: "+err.Error(), http.StatusBadRequest)
		return
	}

	var opLogBytes []byte
	var manifestData map[string]interface{}

	for _, file := range zr.File {
		rc, err := file.Open()
		if err != nil {
			continue
		}
		defer rc.Close()
		content, _ := io.ReadAll(rc)

		if file.Name == "op-log.json" {
			opLogBytes = content
		} else if file.Name == "manifest.json" {
			json.Unmarshal(content, &manifestData)
		}
	}

	if opLogBytes == nil {
		http.Error(w, "op-log.json missing in archive", http.StatusBadRequest)
		return
	}

	// Сверка SHA-256
	sum := sha256.Sum256(opLogBytes)
	actualHash := hex.EncodeToString(sum[:])
	expectedHash, _ := manifestData["sha256"].(string)
	if expectedHash != "" && expectedHash != actualHash {
		http.Error(w, fmt.Sprintf("SHA-256 mismatch: expected %s, got %s", expectedHash, actualHash), http.StatusBadRequest)
		return
	}

	var entries []OpLogEntry
	if err := json.Unmarshal(opLogBytes, &entries); err != nil {
		http.Error(w, "Corrupt op-log JSON: "+err.Error(), http.StatusBadRequest)
		return
	}

	app.mu.Lock()
	defer app.mu.Unlock()

	applied := 0
	for _, e := range entries {
		if app.applyOpEntryLocked(e) {
			applied++
		}
	}

	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	json.NewEncoder(w).Encode(map[string]interface{}{
		"status":      "success",
		"applied":     applied,
		"sha256_ok":   true,
		"node_source": manifestData["node_id"],
	})
}
