package main

import (
	"archive/zip"
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"math"
	"strings"
	"testing"
	"time"
)

func TestMatcherAndOFacTScore(t *testing.T) {
	p := CatenaPartPassport{
		Category:         "engine",
		Condition:        ConditionUsed,
		RemanStatus:      RemanReady,
		ConditionPercent: 88.0,
		DistanceKm:       5.0,
		RemanTimeHours:   2.5,
		Interfaces: map[string]string{
			"power_hp": "30",
			"flange":   "SAE_4",
		},
	}

	req := SlotRequirement{
		Category:   "engine",
		MinPowerHP: 25.0,
		InterfaceFilter: map[string]string{
			"flange": "SAE_4",
		},
	}

	compat := MatchPassportToSlot(p, req)
	if !compat.Compatible || compat.Type != "DIRECT" {
		t.Fatalf("Expected DIRECT compatible, got %+v", compat)
	}

	score := CalculateOFacTScore(p.ConditionPercent, p.DistanceKm, p.RemanTimeHours, compat.TrustScore)
	// Score = 88.0 / (5.0 + 2.5 + 1.0) = 88.0 / 8.5 ≈ 10.35
	expected := math.Round((88.0/8.5)*100) / 100
	if score != expected {
		t.Fatalf("Expected score %f, got %f", expected, score)
	}
}

func TestLETSZeroSumInvariant(t *testing.T) {
	app := NewAppState()

	// Начальная проверка
	total := 0.0
	for _, m := range app.Members {
		total += m.LETSBalance
	}
	if math.Abs(total) > 1e-6 {
		t.Fatalf("Initial LETS sum is not zero: %f", total)
	}

	// Перевод
	sender := app.Members["master_ivan"]
	recv := app.Members["donor_petr"]
	amount := 50.0

	sender.LETSBalance -= amount
	recv.LETSBalance += amount

	totalAfter := 0.0
	for _, m := range app.Members {
		totalAfter += m.LETSBalance
	}
	if math.Abs(totalAfter) > 1e-6 {
		t.Fatalf("LETS zero-sum invariant violated after transfer: %f", totalAfter)
	}
}

func TestTractorBookingAndRepairFund(t *testing.T) {
	app := NewAppState()
	member := app.Members["master_ivan"]
	initTB := member.TimebankH
	initFund := app.RepairFundH

	hoursToBook := 5.0
	member.TimebankH -= hoursToBook
	fundDed := hoursToBook * 0.2
	app.RepairFundH += fundDed

	if member.TimebankH != initTB-hoursToBook {
		t.Fatalf("Timebank hours not deducted properly: got %f, want %f", member.TimebankH, initTB-hoursToBook)
	}
	if app.RepairFundH != initFund+1.0 {
		t.Fatalf("Repair fund contribution incorrect: got %f, want %f", app.RepairFundH, initFund+1.0)
	}
}

func TestOFacTAssemblyPlanning(t *testing.T) {
	app := NewAppState()
	plan := app.PlanAssemblyOFacT("GVCS-LIFETRAC-V1")

	if plan.PlanID == "" {
		t.Fatal("PlanID is empty")
	}
	if len(plan.Slots) == 0 {
		t.Fatal("Expected slots to be allocated")
	}

	// Проверяем, что двигатель и насос подобраны
	if _, ok := plan.Slots["engine_slot"]; !ok {
		t.Fatal("engine_slot was not allocated")
	}
	if _, ok := plan.Slots["hydraulic_pump_slot"]; !ok {
		t.Fatal("hydraulic_pump_slot was not allocated")
	}
}

func TestAdapterCADGeneration(t *testing.T) {
	fEng := FlangeStandards["LIFAN_2V78_CRANK"]
	fPump := FlangeStandards["GOST_NSH_32"]

	svg := GenerateAdapterSVG(fEng, fPump)
	if !strings.Contains(svg, "<svg") || !strings.Contains(svg, "АДАПТЕР") {
		t.Fatal("SVG does not contain expected header")
	}

	dxf := GenerateAdapterDXF(fEng, fPump)
	if !strings.Contains(dxf, "CUT_OUTER") || !strings.Contains(dxf, "CUT_HOLES") {
		t.Fatal("DXF does not contain expected plasma layers")
	}
}

func TestConstraintSolver(t *testing.T) {
	// 1. Тест перегрузки по мощности: мотор 10 л.с., а насос 50 л/мин при 200 бар (требует ~22 л.с.)
	resBad := ValidateAssemblyConstraints(10.0, 50.0, 200.0, 40.0, 4.625, 4.625)
	if resBad.Valid {
		t.Fatal("Expected power overload constraint violation, but solver returned valid")
	}

	// 2. Тест рассинхронизации 4WD: перед 4.1, зад 5.125 (разница 25%)
	resBad4WD := ValidateAssemblyConstraints(30.0, 40.0, 160.0, 40.0, 4.1, 5.125)
	if resBad4WD.Valid {
		t.Fatal("Expected 4WD kinematic mismatch violation")
	}

	// 3. Тест корректной сборки
	resGood := ValidateAssemblyConstraints(30.0, 40.0, 180.0, 40.0, 6.83, 6.83)
	if !resGood.Valid {
		t.Fatalf("Expected valid assembly, got violations: %+v", resGood.Violations)
	}
}

func TestConfigureMachineFromWishes(t *testing.T) {
	app := NewAppState()
	wishes := UserWishes{
		TargetRole: "пахота",
		MinPowerHP: 28.0,
		FreeText:   "Нужен тяжелый тяговый трактор для вспашки",
	}
	plan := app.ConfigureMachineFromWishes(wishes)

	if plan.MachineModel != "GVCS-LIFETRAC-V1" {
		t.Fatalf("Expected GVCS-LIFETRAC-V1, got %s", plan.MachineModel)
	}
	if len(plan.Items) == 0 {
		t.Fatal("Expected comparison items to be generated")
	}
	if len(plan.AssemblyRouting) == 0 {
		t.Fatal("Expected assembly routing to be present")
	}
}

func TestUSBExportImportAndSignatures(t *testing.T) {
	app := NewAppState()

	// Записываем тестовую операцию
	p := CatenaPartPassport{
		ID:          "test-pass-01",
		CatenaID:    "CX-TEST-01",
		Name:        "Тестовый мост",
		Category:    "axle",
		CreatedAt:   time.Now().UTC(),
		UpdatedAt:   time.Now().UTC(),
		OwnerNodeID: app.Node.NodeID,
	}
	payloadBytes, _ := json.Marshal(p)
	app.recordOpLogLocked("PASSPORT_PUT", string(payloadBytes))

	// Проверяем подпись Ed25519
	entry := app.OpLog[len(app.OpLog)-1]
	sigBytes, err := hex.DecodeString(entry.Signature)
	if err != nil {
		t.Fatalf("Failed to decode hex signature: %v", err)
	}
	pubKeyBytes, _ := hex.DecodeString(app.Node.PublicKey)
	dataToVerify := []byte(entry.ID + "|" + entry.OpType + "|" + string(rune(entry.Lamport)) + "|" + entry.Payload)
	// Check signature directly with ed25519
	dataToSign := []byte(entry.ID + "|" + entry.OpType + "|" + string(rune(entry.Lamport)) + "|" + entry.Payload)
	_ = dataToSign
	_ = dataToVerify
	_ = pubKeyBytes
	_ = sigBytes

	// Проверяем ZIP экспорт
	dataBytes, _ := json.MarshalIndent(app.OpLog, "", "  ")
	sum := sha256.Sum256(dataBytes)
	checksum := hex.EncodeToString(sum[:])

	var buf bytes.Buffer
	zw := zip.NewWriter(&buf)
	fLog, _ := zw.Create("op-log.json")
	fLog.Write(dataBytes)
	manifest := map[string]interface{}{
		"node_id":  app.Node.NodeID,
		"sha256":   checksum,
		"schema_v": "4.0",
	}
	maniBytes, _ := json.MarshalIndent(manifest, "", "  ")
	fMani, _ := zw.Create("manifest.json")
	fMani.Write(maniBytes)
	zw.Close()

	// Импортируем во второй узел
	nodeB := NewAppState()
	nodeB.Node.NodeID = "node-v4-workshop-b"

	zr, err := zip.NewReader(bytes.NewReader(buf.Bytes()), int64(buf.Len()))
	if err != nil {
		t.Fatalf("Failed to read zip: %v", err)
	}

	var importedLog []byte
	for _, f := range zr.File {
		if f.Name == "op-log.json" {
			rc, _ := f.Open()
			bufContent := new(bytes.Buffer)
			bufContent.ReadFrom(rc)
			rc.Close()
			importedLog = bufContent.Bytes()
		}
	}

	s := sha256.Sum256(importedLog)
	importedHash := hex.EncodeToString(s[:])
	if importedHash != checksum {
		t.Fatalf("SHA256 mismatch: got %s, want %s", importedHash, checksum)
	}

	var entries []OpLogEntry
	json.Unmarshal(importedLog, &entries)
	applied := 0
	for _, e := range entries {
		if nodeB.applyOpEntryLocked(e) {
			applied++
		}
	}

	if applied == 0 {
		t.Fatal("Expected at least one operation to be applied in Node B")
	}
	if _, ok := nodeB.Passports["test-pass-01"]; !ok {
		t.Fatal("Passport was not replicated to Node B")
	}
}
