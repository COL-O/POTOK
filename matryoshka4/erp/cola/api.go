// Package main — api.go: HTTP REST API и веб-панель COL-A (СОЛА) (:9067).
// Обеспечивает интеграцию со связкой Odoo, Dolibarr, InvenTree, tb-core и 4D ДРАКОН.
package main

import (
	"encoding/json"
	"fmt"
	"net"
	"net/http"
	"os"
	"strconv"
	"strings"
	"time"
)

// ColaAPI — HTTP шлюз независимого доверенного реестра
type ColaAPI struct {
	node       *ColaNode
	federation *FederationEngine
}

// NewColaAPI инициализирует маршруты
func NewColaAPI(node *ColaNode, federation ...*FederationEngine) *ColaAPI {
	var fe *FederationEngine
	if len(federation) > 0 && federation[0] != nil {
		fe = federation[0]
	} else {
		fe = NewFederationEngine(FederationConfig{CommunityID: "comm-varanasi-potok"}, node.KeyPair, node.Ledger)
	}
	return &ColaAPI{node: node, federation: fe}
}

// RegisterRoutes монтирует эндпоинты на http.ServeMux
func (api *ColaAPI) RegisterRoutes(mux *http.ServeMux) {
	// Вспомогательная функция регистрации для обоих префиксов (/api/v1/cola/ и /api/v1/erachain/)
	reg := func(subpath string, handler http.HandlerFunc) {
		mux.HandleFunc("/api/v1/cola/"+subpath, handler)
		mux.HandleFunc("/api/v1/erachain/"+subpath, handler)
	}

	// 1. Статус и инфо узла
	reg("status", api.handleStatus)

	// 2. Блоки и транзакции
	reg("blocks", api.handleBlocks)
	reg("blocks/latest", api.handleLatestBlock)

	// 3. Персоны и репутация (Web-of-Trust)
	reg("persons", api.handlePersons)
	reg("persons/register", api.handleRegisterPerson)
	reg("persons/vouch", api.handleVouchPerson)

	// 4. Активы, паи и балансы
	reg("assets", api.handleAssets)
	reg("balances/", api.handleBalances)
	reg("assets/issue", api.handleIssueAsset)
	reg("assets/transfer", api.handleTransferAsset)

	// 5. Цифровой нотариат чертежей и CAD-файлов
	reg("notary/list", api.handleNotaryList)
	reg("notary/certify", api.handleNotaryCertify)
	reg("notary/", api.handleNotaryCheck)

	// 6. Встроенная децентрализованная биржа (DEX)
	reg("dex/orders", api.handleDexOrders)
	reg("dex/order", api.handleCreateDexOrder)
	reg("dex/trades", api.handleDexTrades)

	// 7. P2P Gossip
	reg("peers/connect", api.handlePeerConnect)
	reg("p2p/tx", api.handleP2PTx)
	reg("p2p/block", api.handleP2PBlock)

	// 8. Межобщинная состыковка и IBC-Lite Федерация
	reg("federation/status", api.handleFederationStatus)
	reg("federation/channels", api.handleFederationChannels)
	reg("federation/communities", api.handleFederationCommunities)
	reg("federation/ibc/send", api.handleFederationIBCSend)
	reg("federation/ibc/receive", api.handleFederationIBCReceive)
	reg("federation/clearing/netting", api.handleFederationNetting)

	// 9. Голосовое управление и озвучка (Vosk STT, Silero TTS)
	reg("voice/command", api.handleVoiceCommand)
	reg("voice/tts", api.handleVoiceTTS)
	reg("voice/stt", api.handleVoiceSTT)

	// 10. Мемпул, настройки ноды и экосистема МАТРЁШКА
	reg("mempool", api.handleMempool)
	reg("settings", api.handleSettings)
	reg("ecosystem/status", api.handleEcosystemStatus)

	// 11. Веб-интерфейс реестра в стиле светлой темы OpenObserve
	mux.HandleFunc("/", api.handleWebDashboard)
}

func (api *ColaAPI) sendJSON(w http.ResponseWriter, status int, data interface{}) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.Header().Set("Access-Control-Allow-Origin", "*")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(data)
}

func (api *ColaAPI) handleStatus(w http.ResponseWriter, r *http.Request) {
	info := api.node.GetInfo()
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status": "OK",
		"node":   info,
	})
}

func (api *ColaAPI) handleBlocks(w http.ResponseWriter, r *http.Request) {
	api.node.Ledger.mu.RLock()
	defer api.node.Ledger.mu.RUnlock()

	fromStr := r.URL.Query().Get("from")
	from := int64(0)
	if fromStr != "" {
		if v, err := strconv.ParseInt(fromStr, 10, 64); err == nil {
			from = v
		}
	}

	blocks := make([]Block, 0)
	for _, b := range api.node.Ledger.blocks {
		if b.Index >= from {
			blocks = append(blocks, b)
		}
	}
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status": "OK",
		"count":  len(blocks),
		"blocks": blocks,
	})
}

func (api *ColaAPI) handleLatestBlock(w http.ResponseWriter, r *http.Request) {
	api.node.Ledger.mu.RLock()
	defer api.node.Ledger.mu.RUnlock()
	last := api.node.Ledger.blocks[len(api.node.Ledger.blocks)-1]
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status": "OK",
		"block":  last,
	})
}

func (api *ColaAPI) handlePersons(w http.ResponseWriter, r *http.Request) {
	api.node.Ledger.mu.RLock()
	defer api.node.Ledger.mu.RUnlock()
	persons := make([]*Person, 0, len(api.node.Ledger.persons))
	for _, p := range api.node.Ledger.persons {
		persons = append(persons, p)
	}
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":  "OK",
		"count":   len(persons),
		"persons": persons,
	})
}

func (api *ColaAPI) handleRegisterPerson(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}
	var req struct {
		Name string `json:"name"`
		Bio  string `json:"bio"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil || req.Name == "" {
		http.Error(w, "Invalid name or bio", http.StatusBadRequest)
		return
	}

	// Генерация новой ключевой пары для персоны (или импорт существующей)
	kp, _ := GenerateKeyPair()
	payload, _ := json.Marshal(Person{
		Address:   kp.Address,
		PublicKey: fmt.Sprintf("%x", kp.PublicKey),
		Name:      req.Name,
		Bio:       req.Bio,
	})

	tNow := time.Now().Unix()
	txData := fmt.Sprintf("%s:%s:%d:%d:%s", TxRegisterPerson, kp.Address, tNow, 1, string(payload))
	txHash := HashBytes([]byte(txData))

	tx := Transaction{
		TxHash:    txHash,
		Type:      TxRegisterPerson,
		Sender:    kp.Address,
		PublicKey: fmt.Sprintf("%x", kp.PublicKey),
		Timestamp: tNow,
		Nonce:     1,
		Payload:   string(payload),
		Signature: SignMessage(kp.PrivateKey, []byte(txHash)),
	}

	if err := api.node.SubmitTransaction(tx); err != nil {
		api.sendJSON(w, http.StatusInternalServerError, map[string]string{"error": err.Error()})
		return
	}

	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":      "OK",
		"message":     "Персона поставлена в мемпул на включение в блок",
		"address":     kp.Address,
		"public_key":  fmt.Sprintf("%x", kp.PublicKey),
		"private_key": fmt.Sprintf("%x", kp.PrivateKey),
		"tx_hash":     tx.TxHash,
	})
}

func (api *ColaAPI) handleVouchPerson(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}
	var req struct {
		TargetAddress string `json:"target_address"`
		Comment       string `json:"comment"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		http.Error(w, "Invalid body", http.StatusBadRequest)
		return
	}

	payload, _ := json.Marshal(req)
	tNow := time.Now().Unix()
	txData := fmt.Sprintf("%s:%s:%d:%d:%s", TxVouchPerson, api.node.KeyPair.Address, tNow, uint64(tNow), string(payload))
	txHash := HashBytes([]byte(txData))

	tx := Transaction{
		TxHash:    txHash,
		Type:      TxVouchPerson,
		Sender:    api.node.KeyPair.Address,
		PublicKey: fmt.Sprintf("%x", api.node.KeyPair.PublicKey),
		Timestamp: tNow,
		Nonce:     uint64(tNow),
		Payload:   string(payload),
		Signature: SignMessage(api.node.KeyPair.PrivateKey, []byte(txHash)),
	}

	if err := api.node.SubmitTransaction(tx); err != nil {
		api.sendJSON(w, http.StatusInternalServerError, map[string]string{"error": err.Error()})
		return
	}
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":  "OK",
		"message": "Поручительство принято в мемпул",
		"tx_hash": tx.TxHash,
	})
}

func (api *ColaAPI) handleAssets(w http.ResponseWriter, r *http.Request) {
	api.node.Ledger.mu.RLock()
	defer api.node.Ledger.mu.RUnlock()
	assets := make([]*Asset, 0, len(api.node.Ledger.assets))
	for _, a := range api.node.Ledger.assets {
		assets = append(assets, a)
	}
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status": "OK",
		"count":  len(assets),
		"assets": assets,
	})
}

func (api *ColaAPI) handleBalances(w http.ResponseWriter, r *http.Request) {
	addr := strings.TrimPrefix(r.URL.Path, "/api/v1/erachain/balances/")
	api.node.Ledger.mu.RLock()
	defer api.node.Ledger.mu.RUnlock()

	bals := api.node.Ledger.balances[addr]
	if bals == nil {
		bals = make(map[string]float64)
	}
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":   "OK",
		"address":  addr,
		"balances": bals,
	})
}

func (api *ColaAPI) handleIssueAsset(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}
	var a Asset
	if err := json.NewDecoder(r.Body).Decode(&a); err != nil || a.Key == "" || a.TotalSupply <= 0 {
		http.Error(w, "Invalid asset data", http.StatusBadRequest)
		return
	}

	payload, _ := json.Marshal(a)
	tNow := time.Now().Unix()
	txData := fmt.Sprintf("%s:%s:%d:%d:%s", TxIssueAsset, api.node.KeyPair.Address, tNow, uint64(tNow), string(payload))
	txHash := HashBytes([]byte(txData))

	tx := Transaction{
		TxHash:    txHash,
		Type:      TxIssueAsset,
		Sender:    api.node.KeyPair.Address,
		PublicKey: fmt.Sprintf("%x", api.node.KeyPair.PublicKey),
		Timestamp: tNow,
		Nonce:     uint64(tNow),
		Payload:   string(payload),
		Signature: SignMessage(api.node.KeyPair.PrivateKey, []byte(txHash)),
	}

	if err := api.node.SubmitTransaction(tx); err != nil {
		api.sendJSON(w, http.StatusInternalServerError, map[string]string{"error": err.Error()})
		return
	}
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":  "OK",
		"message": "Эмиссия актива принята в мемпул",
		"asset":   a.Key,
		"tx_hash": tx.TxHash,
	})
}

func (api *ColaAPI) handleTransferAsset(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}
	var req struct {
		Recipient string  `json:"recipient"`
		AssetKey  string  `json:"asset_key"`
		Amount    float64 `json:"amount"`
		Comment   string  `json:"comment"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil || req.Recipient == "" || req.Amount <= 0 {
		http.Error(w, "Invalid transfer params", http.StatusBadRequest)
		return
	}

	payload, _ := json.Marshal(req)
	tNow := time.Now().Unix()
	txData := fmt.Sprintf("%s:%s:%d:%d:%s", TxTransferAsset, api.node.KeyPair.Address, tNow, uint64(tNow), string(payload))
	txHash := HashBytes([]byte(txData))

	tx := Transaction{
		TxHash:    txHash,
		Type:      TxTransferAsset,
		Sender:    api.node.KeyPair.Address,
		PublicKey: fmt.Sprintf("%x", api.node.KeyPair.PublicKey),
		Timestamp: tNow,
		Nonce:     uint64(tNow),
		Payload:   string(payload),
		Signature: SignMessage(api.node.KeyPair.PrivateKey, []byte(txHash)),
	}

	if err := api.node.SubmitTransaction(tx); err != nil {
		api.sendJSON(w, http.StatusInternalServerError, map[string]string{"error": err.Error()})
		return
	}
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":  "OK",
		"message": "Безкомиссионный перевод отправлен в мемпул",
		"tx_hash": tx.TxHash,
	})
}

func (api *ColaAPI) handleNotaryList(w http.ResponseWriter, r *http.Request) {
	api.node.Ledger.mu.RLock()
	defer api.node.Ledger.mu.RUnlock()
	docs := make([]*NotarizedDocument, 0, len(api.node.Ledger.notarizedDocs))
	for _, d := range api.node.Ledger.notarizedDocs {
		docs = append(docs, d)
	}
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":    "OK",
		"count":     len(docs),
		"documents": docs,
	})
}

func (api *ColaAPI) handleNotaryCheck(w http.ResponseWriter, r *http.Request) {
	hash := strings.TrimPrefix(r.URL.Path, "/api/v1/erachain/notary/")
	api.node.Ledger.mu.RLock()
	defer api.node.Ledger.mu.RUnlock()

	doc, ok := api.node.Ledger.notarizedDocs[hash]
	if !ok {
		api.sendJSON(w, http.StatusNotFound, map[string]string{"status": "NOT_FOUND", "message": "Документ с таким хэшем не найден в реестре"})
		return
	}
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":   "VERIFIED",
		"document": doc,
	})
}

func (api *ColaAPI) handleNotaryCertify(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}
	var doc NotarizedDocument
	if err := json.NewDecoder(r.Body).Decode(&doc); err != nil || doc.DocHash == "" || doc.Title == "" {
		http.Error(w, "Invalid notary data (doc_hash and title required)", http.StatusBadRequest)
		return
	}

	payload, _ := json.Marshal(doc)
	tNow := time.Now().Unix()
	txData := fmt.Sprintf("%s:%s:%d:%d:%s", TxNotarizeDoc, api.node.KeyPair.Address, tNow, uint64(tNow), string(payload))
	txHash := HashBytes([]byte(txData))

	tx := Transaction{
		TxHash:    txHash,
		Type:      TxNotarizeDoc,
		Sender:    api.node.KeyPair.Address,
		PublicKey: fmt.Sprintf("%x", api.node.KeyPair.PublicKey),
		Timestamp: tNow,
		Nonce:     uint64(tNow),
		Payload:   string(payload),
		Signature: SignMessage(api.node.KeyPair.PrivateKey, []byte(txHash)),
	}

	if err := api.node.SubmitTransaction(tx); err != nil {
		api.sendJSON(w, http.StatusInternalServerError, map[string]string{"error": err.Error()})
		return
	}
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":   "OK",
		"message":  "Отпечаток чертежа/файла поставлен в очередь на нотариальное заверение",
		"doc_hash": doc.DocHash,
		"tx_hash":  tx.TxHash,
	})
}

func (api *ColaAPI) handleDexOrders(w http.ResponseWriter, r *http.Request) {
	api.node.Ledger.mu.RLock()
	defer api.node.Ledger.mu.RUnlock()

	orders := make([]*DexOrder, 0)
	for _, o := range api.node.Ledger.dexOrders {
		if o.Status == OrderOpen {
			orders = append(orders, o)
		}
	}
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status": "OK",
		"count":  len(orders),
		"orders": orders,
	})
}

func (api *ColaAPI) handleCreateDexOrder(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}
	var o DexOrder
	if err := json.NewDecoder(r.Body).Decode(&o); err != nil || o.HaveAmount <= 0 || o.WantAmount <= 0 {
		http.Error(w, "Invalid DEX order", http.StatusBadRequest)
		return
	}

	payload, _ := json.Marshal(o)
	tNow := time.Now().Unix()
	txData := fmt.Sprintf("%s:%s:%d:%d:%s", TxCreateDexOrder, api.node.KeyPair.Address, tNow, uint64(tNow), string(payload))
	txHash := HashBytes([]byte(txData))

	tx := Transaction{
		TxHash:    txHash,
		Type:      TxCreateDexOrder,
		Sender:    api.node.KeyPair.Address,
		PublicKey: fmt.Sprintf("%x", api.node.KeyPair.PublicKey),
		Timestamp: tNow,
		Nonce:     uint64(tNow),
		Payload:   string(payload),
		Signature: SignMessage(api.node.KeyPair.PrivateKey, []byte(txHash)),
	}

	if err := api.node.SubmitTransaction(tx); err != nil {
		api.sendJSON(w, http.StatusInternalServerError, map[string]string{"error": err.Error()})
		return
	}
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":  "OK",
		"message": "Заявка на обмен DEX передана в мемпул",
		"tx_hash": tx.TxHash,
	})
}

func (api *ColaAPI) handleDexTrades(w http.ResponseWriter, r *http.Request) {
	api.node.Ledger.mu.RLock()
	defer api.node.Ledger.mu.RUnlock()
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status": "OK",
		"count":  len(api.node.Ledger.trades),
		"trades": api.node.Ledger.trades,
	})
}

func (api *ColaAPI) handlePeerConnect(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}
	var req struct {
		PeerURL string `json:"peer_url"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil || req.PeerURL == "" {
		http.Error(w, "Peer URL required", http.StatusBadRequest)
		return
	}
	_ = api.node.AddPeer(req.PeerURL)
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":  "OK",
		"message": "Сосед добавлен, запущена P2P-синхронизация",
		"peer":    req.PeerURL,
	})
}

func (api *ColaAPI) handleP2PTx(w http.ResponseWriter, r *http.Request) {
	var tx Transaction
	if err := json.NewDecoder(r.Body).Decode(&tx); err != nil {
		http.Error(w, "Invalid tx", http.StatusBadRequest)
		return
	}
	_ = api.node.SubmitTransaction(tx)
	api.sendJSON(w, http.StatusOK, map[string]string{"status": "ACCEPTED"})
}

func (api *ColaAPI) handleP2PBlock(w http.ResponseWriter, r *http.Request) {
	var b Block
	if err := json.NewDecoder(r.Body).Decode(&b); err != nil {
		http.Error(w, "Invalid block", http.StatusBadRequest)
		return
	}
	_ = api.node.Ledger.AddBlock(&b)
	api.sendJSON(w, http.StatusOK, map[string]string{"status": "ACCEPTED"})
}

func (api *ColaAPI) handleVoiceCommand(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}
	var req struct {
		Text string `json:"text"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil || strings.TrimSpace(req.Text) == "" {
		http.Error(w, "Empty text command", http.StatusBadRequest)
		return
	}

	cmd := strings.ToLower(strings.TrimSpace(req.Text))
	info := api.node.GetInfo()

	var action, target, spoken string
	params := make(map[string]interface{})

	if strings.Contains(cmd, "статус") || strings.Contains(cmd, "состояние") || strings.Contains(cmd, "инфо") {
		action = "STATUS"
		target = "overview"
		spoken = fmt.Sprintf("Узел номер %d в сети. Высота цепочки блоков: %d. Верифицировано персон: %d. Заверено документов: %d.",
			info.NodeNumber, info.BlockHeight, info.TotalPersons, info.TotalNotarized)
	} else if strings.Contains(cmd, "блок") {
		action = "NAVIGATE"
		target = "blocks"
		spoken = fmt.Sprintf("Открыт проводник блоков. Текущая высота реестра: %d блоков.", info.BlockHeight)
	} else if strings.Contains(cmd, "нотари") || strings.Contains(cmd, "чертеж") || strings.Contains(cmd, "автор") {
		action = "NAVIGATE"
		target = "notary"
		spoken = fmt.Sprintf("Открыт цифровой нотариат. В реестре зафиксировано %d документов под лицензией CERN Open Hardware.", info.TotalNotarized)
	} else if strings.Contains(cmd, "персон") || strings.Contains(cmd, "соратник") || strings.Contains(cmd, "люди") {
		action = "NAVIGATE"
		target = "persons"
		spoken = fmt.Sprintf("Открыт реестр соратников. Зарегистрировано %d верифицированных персон.", info.TotalPersons)
	} else if strings.Contains(cmd, "бирж") || strings.Contains(cmd, "декс") || strings.Contains(cmd, "dex") || strings.Contains(cmd, "ордер") || strings.Contains(cmd, "бартер") {
		action = "NAVIGATE"
		target = "dex"
		spoken = "Открыта децентрализованная биржа DEX прямого безкомиссионного обмена паев и трудочасов."
	} else if strings.Contains(cmd, "актив") || strings.Contains(cmd, "баланс") || strings.Contains(cmd, "пай") || strings.Contains(cmd, "трудочас") {
		action = "NAVIGATE"
		target = "assets"
		spoken = fmt.Sprintf("Открыт реестр активов и балансов. В обращении %d типов учетных единиц созидательного вклада.", info.TotalAssets)
	} else if strings.Contains(cmd, "пир") || strings.Contains(cmd, "сеть") || strings.Contains(cmd, "p2p") {
		action = "NAVIGATE"
		target = "p2p"
		spoken = fmt.Sprintf("Открыта P2P сеть. Подключено активных пиров: %d.", info.PeersCount)
	} else if strings.Contains(cmd, "настройк") || strings.Contains(cmd, "ключ") || strings.Contains(cmd, "конфиг") {
		action = "NAVIGATE"
		target = "settings"
		spoken = fmt.Sprintf("Открыты параметры узла %s. Порты REST: 9067, P2P: 9066.", info.NodeID)
	} else if strings.Contains(cmd, "api") || strings.Contains(cmd, "консол") || strings.Contains(cmd, "запрос") {
		action = "NAVIGATE"
		target = "api"
		spoken = "Открыта интерактивная API консоль прямого вызова эндпоинтов реестра."
	} else if strings.Contains(cmd, "экосистем") || strings.Contains(cmd, "дракон") || strings.Contains(cmd, "матрёшк") {
		action = "NAVIGATE"
		target = "ecosystem"
		spoken = "Открыт мост экосистемы МАТРЁШКА: 4D ДРАКОН, Catena-X, InvenTree, CozoDB и ClickHouse."
	} else if strings.Contains(cmd, "федерац") || strings.Contains(cmd, "общин") || strings.Contains(cmd, "ibc") || strings.Contains(cmd, "клиринг") || strings.Contains(cmd, "сардекс") {
		action = "NAVIGATE"
		target = "federation"
		spoken = "Открыт шлюз межобщинной состыковки и взаимного кредита IBC-Lite. Задействован протокол кольцевого клиринга Sardex и WIR."
	} else if strings.Contains(cmd, "обнов") || strings.Contains(cmd, "синк") || strings.Contains(cmd, "синхрониз") {
		action = "REFRESH"
		target = "all"
		spoken = "Данные узла и реестра успешно синхронизированы."
	} else {
		action = "UNKNOWN"
		target = "overview"
		spoken = fmt.Sprintf("Команда '%s' принята. Доступны разделы: статус ноды, блоки, нотариат, персоны, активы, биржа, api консоль.", req.Text)
	}

	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":          "OK",
		"action":          action,
		"target":          target,
		"spoken_response": spoken,
		"parameters":      params,
		"received_text":   req.Text,
		"timestamp":       time.Now().Unix(),
	})
}

func (api *ColaAPI) handleVoiceTTS(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}
	var req struct {
		Text    string `json:"text"`
		Speaker string `json:"speaker"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil || strings.TrimSpace(req.Text) == "" {
		http.Error(w, "Invalid text for TTS", http.StatusBadRequest)
		return
	}
	if req.Speaker == "" {
		req.Speaker = "kseniya"
	}

	// Проверяем доступность локального Silero TTS
	sileroActive := false
	if conn, err := net.DialTimeout("tcp", "127.0.0.1:8700", 100*time.Millisecond); err == nil {
		conn.Close()
		sileroActive = true
	} else if conn2, err2 := net.DialTimeout("tcp", "127.0.0.1:8701", 100*time.Millisecond); err2 == nil {
		conn2.Close()
		sileroActive = true
	}

	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":        "OK",
		"silero_active": sileroActive,
		"text":          req.Text,
		"speaker":       req.Speaker,
		"mode":          "BROWSER_AND_SILERO",
		"message":       "Синтез речи готов к воспроизведению",
	})
}

func (api *ColaAPI) handleVoiceSTT(w http.ResponseWriter, r *http.Request) {
	voskActive := false
	if conn, err := net.DialTimeout("tcp", "127.0.0.1:8702", 100*time.Millisecond); err == nil {
		conn.Close()
		voskActive = true
	}

	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":      "OK",
		"vosk_active": voskActive,
		"model":       "vosk-model-small-ru-0.22",
		"supported":   []string{"web-speech-api", "vosk-tcp-8702", "direct-text"},
	})
}

func (api *ColaAPI) handleMempool(w http.ResponseWriter, r *http.Request) {
	mp := api.node.GetMempool()
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":       "OK",
		"count":        len(mp),
		"transactions": mp,
	})
}

func (api *ColaAPI) handleSettings(w http.ResponseWriter, r *http.Request) {
	info := api.node.GetInfo()
	api.node.mu.RLock()
	defer api.node.mu.RUnlock()

	settings := map[string]interface{}{
		"status": "OK",
		"program": map[string]interface{}{
			"official_name": "COL-A",
			"short_name":    "СОЛА",
			"full_title":    "COL-A (СОЛА) // Доверенный Реестр Вклада и Авторства",
		},
		"node": map[string]interface{}{
			"node_number":        info.NodeNumber,
			"is_genesis_node":    info.IsGenesisNode,
			"node_id":            info.NodeID,
			"address":            info.Address,
			"public_key":         fmt.Sprintf("%x", api.node.KeyPair.PublicKey),
			"rest_port":          9067,
			"p2p_port":           9066,
			"data_dir":           "matryoshka4/data/cola",
			"fee_policy":         "0.00 ERA (Zero-Fee Policy)",
			"consensus":          "Proof of Contribution & Web-of-Trust",
			"block_interval":     "4s (on-demand)",
			"supported_licenses": []string{"CERN-OHL-S-v2", "GPLv3", "CC-BY-SA-4.0", "Apache-2.0"},
		},
		"voice": map[string]interface{}{
			"tts_port":      8700,
			"stt_port":      8702,
			"silero_engine": "Silero v4 Neural Russian",
			"vosk_engine":   "Vosk Small Russian",
		},
	}
	api.sendJSON(w, http.StatusOK, settings)
}

func (api *ColaAPI) handleEcosystemStatus(w http.ResponseWriter, r *http.Request) {
	checkPort := func(port int) bool {
		conn, err := net.DialTimeout("tcp", fmt.Sprintf("127.0.0.1:%d", port), 150*time.Millisecond)
		if err != nil {
			return false
		}
		conn.Close()
		return true
	}

	services := []map[string]interface{}{
		{"name": "COL-A (СОЛА) Node #0", "port": 9067, "url": "http://127.0.0.1:9067", "category": "DLT / Нотариат", "active": true},
		{"name": "COL-A (СОЛА) P2P Gossip", "port": 9066, "category": "P2P Сеть", "active": true},
		{"name": "Нервная Система & 4D ДРАКОН", "port": 8003, "url": "http://127.0.0.1:8003", "category": "Нейро-Симбиоз", "active": checkPort(8003)},
		{"name": "tb-core Catena-X & OFacT", "port": 3300, "url": "http://127.0.0.1:3300", "category": "Цифровые Паспорта", "active": checkPort(3300)},
		{"name": "InvenTree BOM & WMS", "port": 8001, "url": "http://127.0.0.1:8001", "category": "Склад и Детали", "active": checkPort(8001)},
		{"name": "RoboFactory CozoDB Datalog", "port": 8002, "url": "http://127.0.0.1:8002", "category": "Робо-Сборка", "active": checkPort(8002)},
		{"name": "ClickHouse OLAP chdb", "port": 8123, "url": "http://127.0.0.1:8123", "category": "Аналитика", "active": checkPort(8123)},
		{"name": "OpenObserve O2 Телеметрия", "port": 5080, "url": "http://127.0.0.1:5080", "category": "Наблюдаемость", "active": checkPort(5080)},
		{"name": "Silero TTS Озвучка", "port": 8700, "url": "http://127.0.0.1:8700", "category": "Голос / Синтез", "active": checkPort(8700) || checkPort(8701)},
		{"name": "Vosk STT Распознавание", "port": 8702, "category": "Голос / Ввод", "active": checkPort(8702)},
	}

	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":   "OK",
		"services": services,
	})
}

func (api *ColaAPI) handleWebDashboard(w http.ResponseWriter, r *http.Request) {
	if r.URL.Path != "/" && r.URL.Path != "/index.html" {
		http.NotFound(w, r)
		return
	}

	possiblePaths := []string{
		"matryoshka4/erp/cola/web/index.html",
		"matryoshka4/erp/erachain/web/index.html",
		"web/index.html",
		"/home/user/POTOK/matryoshka4/erp/cola/web/index.html",
		"/home/user/POTOK/matryoshka4/erp/erachain/web/index.html",
	}
	for _, p := range possiblePaths {
		if content, err := os.ReadFile(p); err == nil && len(content) > 0 {
			w.Header().Set("Content-Type", "text/html; charset=utf-8")
			w.WriteHeader(http.StatusOK)
			_, _ = w.Write(content)
			return
		}
	}

	info := api.node.GetInfo()
	html := fmt.Sprintf(`<!DOCTYPE html>
<html lang="ru"><head><meta charset="UTF-8"><title>COL-A (СОЛА) Node #%d</title></head>
<body><h2>COL-A (СОЛА) Node #%d (%s)</h2><p>Height: %d</p></body></html>`,
		info.NodeNumber, info.NodeNumber, info.Address, info.BlockHeight)

	w.Header().Set("Content-Type", "text/html; charset=utf-8")
	w.WriteHeader(http.StatusOK)
	_, _ = w.Write([]byte(html))
}

// ----------------------------------------------------------------------------
// Межобщинная Состыковка и IBC-Lite Федерация
// ----------------------------------------------------------------------------

func (api *ColaAPI) handleFederationStatus(w http.ResponseWriter, r *http.Request) {
	if api.federation == nil {
		api.sendJSON(w, http.StatusOK, map[string]string{"status": "DISABLED"})
		return
	}
	api.sendJSON(w, http.StatusOK, api.federation.GetFederationSummary())
}

func (api *ColaAPI) handleFederationChannels(w http.ResponseWriter, r *http.Request) {
	if api.federation == nil {
		api.sendJSON(w, http.StatusNotFound, map[string]string{"error": "federation not initialized"})
		return
	}
	if r.Method == http.MethodPost {
		var ch TrustCreditLine
		if err := json.NewDecoder(r.Body).Decode(&ch); err != nil {
			api.sendJSON(w, http.StatusBadRequest, map[string]string{"error": "неверный JSON"})
			return
		}
		api.federation.mu.Lock()
		if ch.ChannelID == "" {
			ch.ChannelID = fmt.Sprintf("channel-%d", time.Now().Unix()%10000)
		}
		ch.Status = ChannelActive
		ch.CreatedAt = time.Now().Unix()
		api.federation.Channels[ch.ChannelID] = &ch
		api.federation.mu.Unlock()
		api.sendJSON(w, http.StatusCreated, ch)
		return
	}
	api.federation.mu.RLock()
	channels := make([]*TrustCreditLine, 0, len(api.federation.Channels))
	for _, c := range api.federation.Channels {
		channels = append(channels, c)
	}
	api.federation.mu.RUnlock()
	api.sendJSON(w, http.StatusOK, map[string]interface{}{"status": "OK", "count": len(channels), "channels": channels})
}

func (api *ColaAPI) handleFederationCommunities(w http.ResponseWriter, r *http.Request) {
	if api.federation == nil {
		api.sendJSON(w, http.StatusNotFound, map[string]string{"error": "federation not initialized"})
		return
	}
	if r.Method == http.MethodPost {
		var comm CommunityPassport
		if err := json.NewDecoder(r.Body).Decode(&comm); err != nil {
			api.sendJSON(w, http.StatusBadRequest, map[string]string{"error": "неверный JSON"})
			return
		}
		api.federation.mu.Lock()
		comm.JoinedAt = time.Now().Unix()
		api.federation.Communities[comm.CommunityID] = &comm
		api.federation.mu.Unlock()
		api.sendJSON(w, http.StatusCreated, comm)
		return
	}
	api.federation.mu.RLock()
	comms := make([]*CommunityPassport, 0, len(api.federation.Communities))
	for _, c := range api.federation.Communities {
		comms = append(comms, c)
	}
	api.federation.mu.RUnlock()
	api.sendJSON(w, http.StatusOK, map[string]interface{}{"status": "OK", "count": len(comms), "communities": comms})
}

func (api *ColaAPI) handleFederationIBCSend(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		api.sendJSON(w, http.StatusMethodNotAllowed, map[string]string{"error": "POST only"})
		return
	}
	var req struct {
		ChannelID string        `json:"channel_id"`
		Type      IBCPacketType `json:"type"`
		Payload   interface{}   `json:"payload"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil || req.ChannelID == "" {
		api.sendJSON(w, http.StatusBadRequest, map[string]string{"error": "неверный запрос"})
		return
	}
	packet, err := api.federation.SendPacket(req.ChannelID, req.Type, req.Payload)
	if err != nil {
		api.sendJSON(w, http.StatusBadRequest, map[string]string{"error": err.Error()})
		return
	}
	api.sendJSON(w, http.StatusOK, map[string]interface{}{"status": "OK", "packet": packet})
}

func (api *ColaAPI) handleFederationIBCReceive(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		api.sendJSON(w, http.StatusMethodNotAllowed, map[string]string{"error": "POST only"})
		return
	}
	var packet IBCPacket
	if err := json.NewDecoder(r.Body).Decode(&packet); err != nil {
		api.sendJSON(w, http.StatusBadRequest, map[string]string{"error": "неверный JSON пакета"})
		return
	}
	ack, err := api.federation.ReceivePacket(&packet)
	if err != nil {
		api.sendJSON(w, http.StatusBadRequest, map[string]string{"error": err.Error()})
		return
	}
	api.sendJSON(w, http.StatusOK, map[string]interface{}{"status": "OK", "ack": ack})
}

func (api *ColaAPI) handleFederationNetting(w http.ResponseWriter, r *http.Request) {
	offset, err := api.federation.MultilateralNetting()
	if err != nil {
		api.sendJSON(w, http.StatusInternalServerError, map[string]string{"error": err.Error()})
		return
	}
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status":       "OK",
		"offset_hours": offset,
		"message":      fmt.Sprintf("Кольцевой клиринг Sardex/WIR успешно выполнен: погашено %.2f часов обязательств без денег", offset),
	})
}
