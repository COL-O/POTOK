// Package main — cola_test.go: Модульные тесты ядра COL-A на Go.
package main

import (
	"encoding/json"
	"fmt"
	"os"
	"testing"
	"time"
)

func TestColaCryptoAndAddressing(t *testing.T) {
	kp, err := GenerateKeyPair()
	if err != nil {
		t.Fatalf("GenerateKeyPair failed: %v", err)
	}
	if len(kp.Address) < 6 || kp.Address[:3] != "ERA" {
		t.Fatalf("Invalid address format: %s", kp.Address)
	}

	msg := []byte("Патент на открытый чертеж мини-трактора LifeTrac V1")
	sig := SignMessage(kp.PrivateKey, msg)

	if !VerifySignature(fmt.Sprintf("%x", kp.PublicKey), msg, sig) {
		t.Fatalf("Signature verification failed")
	}

	if VerifySignature(fmt.Sprintf("%x", kp.PublicKey), []byte("Фальшивка"), sig) {
		t.Fatalf("Fake message should not verify")
	}
}

func TestColaGenesisAndLedger(t *testing.T) {
	testDir := "/tmp/test_cola_ledger"
	_ = os.RemoveAll(testDir)
	defer os.RemoveAll(testDir)

	masterKp := KeyPairFromSeed([]byte("TEST-SEED-MASTER-0"))
	ledger, err := NewColaLedger(testDir, masterKp)
	if err != nil {
		t.Fatalf("NewColaLedger failed: %v", err)
	}

	// Проверка генезис-блока #0
	if len(ledger.blocks) != 1 {
		t.Fatalf("Expected 1 block (Genesis), got %d", len(ledger.blocks))
	}
	b0 := ledger.blocks[0]
	if b0.Index != 0 {
		t.Fatalf("Genesis block index must be 0, got %d", b0.Index)
	}

	// Проверка Мастера #0
	master, ok := ledger.persons[masterKp.Address]
	if !ok || master.Status != StatusMasterCooperator {
		t.Fatalf("Master #0 not found or wrong status: %v", master)
	}

	// Проверка начальных балансов
	labBal := ledger.getBalance(masterKp.Address, "LABOR_HOUR")
	if labBal < 10000.0 {
		t.Fatalf("Expected 10000 LABOR_HOUR, got %.2f", labBal)
	}
}

func TestColaPersonsAndVouching(t *testing.T) {
	testDir := "/tmp/test_cola_persons"
	_ = os.RemoveAll(testDir)
	defer os.RemoveAll(testDir)

	masterKp := KeyPairFromSeed([]byte("TEST-SEED-MASTER-0"))
	ledger, _ := NewColaLedger(testDir, masterKp)
	node := NewColaNode(0, masterKp, ledger)

	// 1. Регистрация нового соратника
	workerKp, _ := GenerateKeyPair()
	regPayload, _ := json.Marshal(Person{
		Address:   workerKp.Address,
		PublicKey: fmt.Sprintf("%x", workerKp.PublicKey),
		Name:      "Иван Токарь-Сварщик",
		Bio:       "Мастер ЧПУ и гидрооборудования",
	})

	tNow := time.Now().Unix()
	txRegData := fmt.Sprintf("%s:%s:%d:%d:%s", TxRegisterPerson, workerKp.Address, tNow, 1, string(regPayload))
	txRegHash := HashBytes([]byte(txRegData))

	txReg := Transaction{
		TxHash:    txRegHash,
		Type:      TxRegisterPerson,
		Sender:    workerKp.Address,
		PublicKey: fmt.Sprintf("%x", workerKp.PublicKey),
		Timestamp: tNow,
		Nonce:     1,
		Payload:   string(regPayload),
		Signature: SignMessage(workerKp.PrivateKey, []byte(txRegHash)),
	}

	if err := node.SubmitTransaction(txReg); err != nil {
		t.Fatalf("SubmitTx Register failed: %v", err)
	}

	// Форжинг блока #1
	node.forgeBlockIfPending()
	if len(ledger.blocks) != 2 {
		t.Fatalf("Expected 2 blocks after reg, got %d", len(ledger.blocks))
	}

	worker, ok := ledger.persons[workerKp.Address]
	if !ok {
		t.Fatalf("Worker person not registered in ledger")
	}
	if worker.Status != StatusUnconfirmed {
		t.Fatalf("Initial status must be UNCONFIRMED, got %s", worker.Status)
	}

	// 2. Заверка Мастером #0 (Vouch)
	vouchPayload, _ := json.Marshal(map[string]string{
		"target_address": workerKp.Address,
		"comment":        "Проверен лично в цехе, подтверждаю статус созидателя",
	})
	tVouch := time.Now().Unix()
	txVouchData := fmt.Sprintf("%s:%s:%d:%d:%s", TxVouchPerson, masterKp.Address, tVouch, 2, string(vouchPayload))
	txVouchHash := HashBytes([]byte(txVouchData))

	txVouch := Transaction{
		TxHash:    txVouchHash,
		Type:      TxVouchPerson,
		Sender:    masterKp.Address,
		PublicKey: fmt.Sprintf("%x", masterKp.PublicKey),
		Timestamp: tVouch,
		Nonce:     2,
		Payload:   string(vouchPayload),
		Signature: SignMessage(masterKp.PrivateKey, []byte(txVouchHash)),
	}

	_ = node.SubmitTransaction(txVouch)
	node.forgeBlockIfPending()

	if worker.Status != StatusVerifiedCitizen {
		t.Fatalf("After vouch status must be VERIFIED_CITIZEN, got %s", worker.Status)
	}
	if worker.VouchesCount != 1 {
		t.Fatalf("VouchesCount must be 1, got %d", worker.VouchesCount)
	}
}

func TestColaNotaryAndCADAttribution(t *testing.T) {
	testDir := "/tmp/test_cola_notary"
	_ = os.RemoveAll(testDir)
	defer os.RemoveAll(testDir)

	masterKp := KeyPairFromSeed([]byte("TEST-SEED-MASTER-0"))
	ledger, _ := NewColaLedger(testDir, masterKp)
	node := NewColaNode(0, masterKp, ledger)

	// Нотариальное заверение чертежа адаптера насоса НШ-32
	cadHash := HashBytes([]byte("CAD-DXF-PUMP-ADAPTER-DRAWING-VERSION-1.0"))
	docPayload, _ := json.Marshal(NotarizedDocument{
		DocHash:    cadHash,
		Title:      "Чертеж ЧПУ-фланца адаптера НШ-32 к Lifan 2V78F",
		DocType:    "CAD_DXF",
		AuthorName: "Артель ПОТОК",
		License:    "CERN-OHL-S-v2",
		PayloadURI: "matryoshka4/cad/adapter_ns32.dxf",
	})

	tNow := time.Now().Unix()
	txData := fmt.Sprintf("%s:%s:%d:%d:%s", TxNotarizeDoc, masterKp.Address, tNow, 3, string(docPayload))
	txHash := HashBytes([]byte(txData))

	txNotary := Transaction{
		TxHash:    txHash,
		Type:      TxNotarizeDoc,
		Sender:    masterKp.Address,
		PublicKey: fmt.Sprintf("%x", masterKp.PublicKey),
		Timestamp: tNow,
		Nonce:     3,
		Payload:   string(docPayload),
		Signature: SignMessage(masterKp.PrivateKey, []byte(txHash)),
	}

	if err := node.SubmitTransaction(txNotary); err != nil {
		t.Fatalf("SubmitTx Notary failed: %v", err)
	}

	node.forgeBlockIfPending()

	certDoc, ok := ledger.notarizedDocs[cadHash]
	if !ok {
		t.Fatalf("Notarized doc not found by hash")
	}
	if certDoc.Title != "Чертеж ЧПУ-фланца адаптера НШ-32 к Lifan 2V78F" {
		t.Fatalf("Doc title mismatch: %s", certDoc.Title)
	}
	if certDoc.BlockHeight != 1 {
		t.Fatalf("Expected BlockHeight 1, got %d", certDoc.BlockHeight)
	}
}

func TestColaDexDirectBarter(t *testing.T) {
	testDir := "/tmp/test_cola_dex"
	_ = os.RemoveAll(testDir)
	defer os.RemoveAll(testDir)

	masterKp := KeyPairFromSeed([]byte("TEST-SEED-MASTER-0"))
	workerKp := KeyPairFromSeed([]byte("TEST-SEED-WORKER-1"))
	ledger, _ := NewColaLedger(testDir, masterKp)
	node := NewColaNode(0, masterKp, ledger)

	// Начислим работнику паи LIFETRAC_SHARE
	ledger.setBalance(workerKp.Address, "LIFETRAC_SHARE", 5.0)

	// Мастер хочет купить 1 LIFETRAC_SHARE за 20 LABOR_HOUR
	orderMasterPayload, _ := json.Marshal(DexOrder{
		HaveAsset:  "LABOR_HOUR",
		HaveAmount: 20.0,
		WantAsset:  "LIFETRAC_SHARE",
		WantAmount: 1.0,
	})
	t1 := time.Now().Unix()
	txData1 := fmt.Sprintf("%s:%s:%d:%d:%s", TxCreateDexOrder, masterKp.Address, t1, 10, string(orderMasterPayload))
	txHash1 := HashBytes([]byte(txData1))
	_ = node.SubmitTransaction(Transaction{
		TxHash:    txHash1,
		Type:      TxCreateDexOrder,
		Sender:    masterKp.Address,
		PublicKey: fmt.Sprintf("%x", masterKp.PublicKey),
		Timestamp: t1,
		Nonce:     10,
		Payload:   string(orderMasterPayload),
		Signature: SignMessage(masterKp.PrivateKey, []byte(txHash1)),
	})

	// Работник готов продать 1 LIFETRAC_SHARE за 20 LABOR_HOUR
	orderWorkerPayload, _ := json.Marshal(DexOrder{
		HaveAsset:  "LIFETRAC_SHARE",
		HaveAmount: 1.0,
		WantAsset:  "LABOR_HOUR",
		WantAmount: 20.0,
	})
	t2 := t1 + 1
	txData2 := fmt.Sprintf("%s:%s:%d:%d:%s", TxCreateDexOrder, workerKp.Address, t2, 11, string(orderWorkerPayload))
	txHash2 := HashBytes([]byte(txData2))
	_ = node.SubmitTransaction(Transaction{
		TxHash:    txHash2,
		Type:      TxCreateDexOrder,
		Sender:    workerKp.Address,
		PublicKey: fmt.Sprintf("%x", workerKp.PublicKey),
		Timestamp: t2,
		Nonce:     11,
		Payload:   string(orderWorkerPayload),
		Signature: SignMessage(workerKp.PrivateKey, []byte(txHash2)),
	})

	// Форжинг блока с двумя ордерами
	node.forgeBlockIfPending()

	// Сведение ордеров на DEX
	trades := ledger.MatchOrders()
	if len(trades) != 1 {
		t.Fatalf("Expected 1 DEX trade, got %d", len(trades))
	}

	trade := trades[0]
	if (trade.AmountA != 20.0 || trade.AmountB != 1.0) && (trade.AmountA != 1.0 || trade.AmountB != 20.0) {
		t.Fatalf("Trade amounts mismatch: %.2f and %.2f", trade.AmountA, trade.AmountB)
	}

	// Проверка итоговых балансов
	workerLaborBal := ledger.getBalance(workerKp.Address, "LABOR_HOUR")
	if workerLaborBal != 20.0 {
		t.Fatalf("Worker should receive 20 LABOR_HOUR, got %.2f", workerLaborBal)
	}
	workerShareBal := ledger.getBalance(workerKp.Address, "LIFETRAC_SHARE")
	if workerShareBal != 4.0 {
		t.Fatalf("Worker should have 4 LIFETRAC_SHARE left, got %.2f", workerShareBal)
	}
}

func TestColaFederationRegistrationAndChannels(t *testing.T) {
	testDir := "/tmp/test_cola_fed"
	_ = os.RemoveAll(testDir)
	defer os.RemoveAll(testDir)

	masterKp, _ := GenerateKeyPair()
	ledger, _ := NewColaLedger(testDir, masterKp)

	fedConfig := FederationConfig{
		CommunityID:             "comm-varanasi-potok",
		AutoAcceptTrustedOrders: true,
		MaxUnsettledLaborHours:  250.0,
	}
	engine := NewFederationEngine(fedConfig, masterKp, ledger)

	summary := engine.GetFederationSummary()
	if summary["connected_communities"].(int) != 2 {
		t.Fatalf("Expected 2 seed communities, got %d", summary["connected_communities"].(int))
	}
	if summary["active_ibc_channels"].(int) != 2 {
		t.Fatalf("Expected 2 active IBC channels, got %d", summary["active_ibc_channels"].(int))
	}
}

func TestColaFederationIBCPacketExchange(t *testing.T) {
	testDir := "/tmp/test_cola_ibc"
	_ = os.RemoveAll(testDir)
	defer os.RemoveAll(testDir)

	masterKp, _ := GenerateKeyPair()
	ledger, _ := NewColaLedger(testDir, masterKp)

	engine := NewFederationEngine(FederationConfig{CommunityID: "comm-varanasi-potok"}, masterKp, ledger)

	// 1. Отправка пакета межобщинного наряда в дружественный фаблаб
	orderPayload := map[string]interface{}{
		"work_order_id":  "WO-LT-01",
		"component_sku":  "LT-FLN-32",
		"component_name": "Фланец НШ-32",
		"quantity":       4,
		"hours_promised": 18.0,
	}

	packet, err := engine.SendPacket("channel-km-01", PacketDistributedOrder, orderPayload)
	if err != nil {
		t.Fatalf("SendPacket failed: %v", err)
	}
	if packet.Sequence != 1 {
		t.Fatalf("Expected sequence 1, got %d", packet.Sequence)
	}
	if packet.Signature == "" {
		t.Fatalf("Expected non-empty Ed25519 signature in IBC packet")
	}

	// 2. Приём встречного пакета перевода трудочасов
	transferPayload, _ := json.Marshal(map[string]interface{}{
		"hours":       12.5,
		"description": "Взаимозачёт за семенной фонд пшеницы",
	})
	incomingPacket := &IBCPacket{
		Sequence:        101,
		SourceChannel:   "channel-dz-01",
		Type:            PacketTransferLabor,
		SenderCommunity: "comm-dobraya-zemlya",
		Payload:         string(transferPayload),
		Signature:       "mock-signature-ed25519",
		Timestamp:       time.Now().Unix(),
	}

	ack, err := engine.ReceivePacket(incomingPacket)
	if err != nil {
		t.Fatalf("ReceivePacket failed: %v", err)
	}
	if ack.Status != AckSuccess {
		t.Fatalf("Expected AckSuccess, got %s", ack.Status)
	}
}

func TestColaFederationMultilateralNetting(t *testing.T) {
	testDir := "/tmp/test_cola_netting"
	_ = os.RemoveAll(testDir)
	defer os.RemoveAll(testDir)

	masterKp, _ := GenerateKeyPair()
	ledger, _ := NewColaLedger(testDir, masterKp)

	engine := NewFederationEngine(FederationConfig{CommunityID: "comm-varanasi-potok"}, masterKp, ledger)

	// До неттинга: channel-dz-01 = +24.5 ч, channel-km-01 = -18.0 ч
	offset, err := engine.MultilateralNetting()
	if err != nil {
		t.Fatalf("MultilateralNetting failed: %v", err)
	}
	if offset != 18.0 {
		t.Fatalf("Expected offset 18.0 hours, got %.2f", offset)
	}

	// После неттинга: channel-dz-01 должен стать 24.5 - 18.0 = 6.5 ч, а channel-km-01 должен стать 0.0 ч
	ch1 := engine.Channels["channel-dz-01"]
	ch2 := engine.Channels["channel-km-01"]
	if ch1.CurrentBalanceLabor != 6.5 {
		t.Fatalf("Expected ch1 balance 6.5, got %.2f", ch1.CurrentBalanceLabor)
	}
	if ch2.CurrentBalanceLabor != 0.0 {
		t.Fatalf("Expected ch2 balance 0.0, got %.2f", ch2.CurrentBalanceLabor)
	}
}
