// Package main — api.go: HTTP REST API и веб-панель Erachain (:9067).
// Обеспечивает интеграцию со связкой Odoo, Dolibarr, InvenTree, tb-core и 4D ДРАКОН.
package main

import (
	"encoding/json"
	"fmt"
	"net/http"
	"strconv"
	"strings"
	"time"
)

// ErachainAPI — HTTP шлюз независимого доверенного реестра
type ErachainAPI struct {
	node *ErachainNode
}

// NewErachainAPI инициализирует маршруты
func NewErachainAPI(node *ErachainNode) *ErachainAPI {
	return &ErachainAPI{node: node}
}

// RegisterRoutes монтирует эндпоинты на http.ServeMux
func (api *ErachainAPI) RegisterRoutes(mux *http.ServeMux) {
	// 1. Статус и инфо узла
	mux.HandleFunc("/api/v1/erachain/status", api.handleStatus)

	// 2. Блоки и транзакции
	mux.HandleFunc("/api/v1/erachain/blocks", api.handleBlocks)
	mux.HandleFunc("/api/v1/erachain/blocks/latest", api.handleLatestBlock)

	// 3. Персоны и репутация (Web-of-Trust)
	mux.HandleFunc("/api/v1/erachain/persons", api.handlePersons)
	mux.HandleFunc("/api/v1/erachain/persons/register", api.handleRegisterPerson)
	mux.HandleFunc("/api/v1/erachain/persons/vouch", api.handleVouchPerson)

	// 4. Активы, паи и балансы
	mux.HandleFunc("/api/v1/erachain/assets", api.handleAssets)
	mux.HandleFunc("/api/v1/erachain/balances/", api.handleBalances)
	mux.HandleFunc("/api/v1/erachain/assets/issue", api.handleIssueAsset)
	mux.HandleFunc("/api/v1/erachain/assets/transfer", api.handleTransferAsset)

	// 5. Цифровой нотариат чертежей и CAD-файлов
	mux.HandleFunc("/api/v1/erachain/notary/list", api.handleNotaryList)
	mux.HandleFunc("/api/v1/erachain/notary/certify", api.handleNotaryCertify)
	mux.HandleFunc("/api/v1/erachain/notary/", api.handleNotaryCheck)

	// 6. Встроенная децентрализованная биржа (DEX)
	mux.HandleFunc("/api/v1/erachain/dex/orders", api.handleDexOrders)
	mux.HandleFunc("/api/v1/erachain/dex/order", api.handleCreateDexOrder)
	mux.HandleFunc("/api/v1/erachain/dex/trades", api.handleDexTrades)

	// 7. P2P Gossip
	mux.HandleFunc("/api/v1/erachain/peers/connect", api.handlePeerConnect)
	mux.HandleFunc("/api/v1/erachain/p2p/tx", api.handleP2PTx)
	mux.HandleFunc("/api/v1/erachain/p2p/block", api.handleP2PBlock)

	// 8. Веб-интерфейс реестра
	mux.HandleFunc("/", api.handleWebDashboard)
}

func (api *ErachainAPI) sendJSON(w http.ResponseWriter, status int, data interface{}) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.Header().Set("Access-Control-Allow-Origin", "*")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(data)
}

func (api *ErachainAPI) handleStatus(w http.ResponseWriter, r *http.Request) {
	info := api.node.GetInfo()
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status": "OK",
		"node":   info,
	})
}

func (api *ErachainAPI) handleBlocks(w http.ResponseWriter, r *http.Request) {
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

func (api *ErachainAPI) handleLatestBlock(w http.ResponseWriter, r *http.Request) {
	api.node.Ledger.mu.RLock()
	defer api.node.Ledger.mu.RUnlock()
	last := api.node.Ledger.blocks[len(api.node.Ledger.blocks)-1]
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status": "OK",
		"block":  last,
	})
}

func (api *ErachainAPI) handlePersons(w http.ResponseWriter, r *http.Request) {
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

func (api *ErachainAPI) handleRegisterPerson(w http.ResponseWriter, r *http.Request) {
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

func (api *ErachainAPI) handleVouchPerson(w http.ResponseWriter, r *http.Request) {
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

func (api *ErachainAPI) handleAssets(w http.ResponseWriter, r *http.Request) {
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

func (api *ErachainAPI) handleBalances(w http.ResponseWriter, r *http.Request) {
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

func (api *ErachainAPI) handleIssueAsset(w http.ResponseWriter, r *http.Request) {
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

func (api *ErachainAPI) handleTransferAsset(w http.ResponseWriter, r *http.Request) {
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

func (api *ErachainAPI) handleNotaryList(w http.ResponseWriter, r *http.Request) {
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

func (api *ErachainAPI) handleNotaryCheck(w http.ResponseWriter, r *http.Request) {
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

func (api *ErachainAPI) handleNotaryCertify(w http.ResponseWriter, r *http.Request) {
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

func (api *ErachainAPI) handleDexOrders(w http.ResponseWriter, r *http.Request) {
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

func (api *ErachainAPI) handleCreateDexOrder(w http.ResponseWriter, r *http.Request) {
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

func (api *ErachainAPI) handleDexTrades(w http.ResponseWriter, r *http.Request) {
	api.node.Ledger.mu.RLock()
	defer api.node.Ledger.mu.RUnlock()
	api.sendJSON(w, http.StatusOK, map[string]interface{}{
		"status": "OK",
		"count":  len(api.node.Ledger.trades),
		"trades": api.node.Ledger.trades,
	})
}

func (api *ErachainAPI) handlePeerConnect(w http.ResponseWriter, r *http.Request) {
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

func (api *ErachainAPI) handleP2PTx(w http.ResponseWriter, r *http.Request) {
	var tx Transaction
	if err := json.NewDecoder(r.Body).Decode(&tx); err != nil {
		http.Error(w, "Invalid tx", http.StatusBadRequest)
		return
	}
	_ = api.node.SubmitTransaction(tx)
	api.sendJSON(w, http.StatusOK, map[string]string{"status": "ACCEPTED"})
}

func (api *ErachainAPI) handleP2PBlock(w http.ResponseWriter, r *http.Request) {
	var b Block
	if err := json.NewDecoder(r.Body).Decode(&b); err != nil {
		http.Error(w, "Invalid block", http.StatusBadRequest)
		return
	}
	_ = api.node.Ledger.AddBlock(&b)
	api.sendJSON(w, http.StatusOK, map[string]string{"status": "ACCEPTED"})
}

func (api *ErachainAPI) handleWebDashboard(w http.ResponseWriter, r *http.Request) {
	if r.URL.Path != "/" && r.URL.Path != "/index.html" {
		http.NotFound(w, r)
		return
	}
	info := api.node.GetInfo()

	html := fmt.Sprintf(`<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="UTF-8">
  <title>🏛️ ERACHAIN-GO // Доверенный Реестр Вклада и Авторства</title>
  <style>
    :root {
      --bg: #030712;
      --card-bg: #090f20;
      --border: #1e293b;
      --cyan: #38bdf8;
      --amber: #f59e0b;
      --emerald: #10b981;
      --text: #f8fafc;
      --dim: #94a3b8;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body { background: var(--bg); color: var(--text); font-family: system-ui, sans-serif; padding: 20px; }
    header { display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid var(--border); padding-bottom: 14px; margin-bottom: 20px; }
    h1 { font-size: 18px; color: var(--cyan); display: flex; align-items: center; gap: 8px; }
    .badge { font-size: 11px; padding: 3px 8px; border-radius: 999px; background: rgba(56,189,248,0.15); border: 1px solid var(--cyan); color: var(--cyan); }
    .grid-metrics { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 20px; }
    .metric-card { background: var(--card-bg); border: 1px solid var(--border); border-radius: 8px; padding: 12px; text-align: center; }
    .metric-title { font-size: 11px; color: var(--dim); margin-bottom: 4px; }
    .metric-val { font-size: 18px; font-weight: 800; color: var(--amber); }
    .grid-main { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
    .section-card { background: var(--card-bg); border: 1px solid var(--border); border-radius: 8px; padding: 14px; }
    .section-title { font-size: 13px; font-weight: 700; color: var(--cyan); margin-bottom: 10px; display: flex; justify-content: space-between; }
    .item-row { background: #030712; border: 1px solid var(--border); border-radius: 6px; padding: 8px 10px; margin-bottom: 6px; font-size: 11px; }
    .mono { font-family: monospace; }
  </style>
</head>
<body>
  <header>
    <div>
      <h1>🏛️ ERACHAIN-GO // Доверенный Реестр Вклада и Авторства</h1>
      <div style="font-size:11px; color:var(--dim); margin-top:3px;">Узел #%d • Сайдчейн открытого производства «ПОТОК» • Порт :9067</div>
    </div>
    <div>
      <span class="badge">Генезис Нода #%d: %s</span>
    </div>
  </header>

  <div class="grid-metrics">
    <div class="metric-card">
      <div class="metric-title">Высота Блокчейна:</div>
      <div class="metric-val" style="color:var(--cyan);">#%d</div>
    </div>
    <div class="metric-card">
      <div class="metric-title">Верифицированных Персон:</div>
      <div class="metric-val" style="color:var(--emerald);">%d</div>
    </div>
    <div class="metric-card">
      <div class="metric-title">Заверенных Чертежей / CAD:</div>
      <div class="metric-val" style="color:var(--amber);">%d</div>
    </div>
    <div class="metric-card">
      <div class="metric-title">Учетных Единиц / Паев:</div>
      <div class="metric-val">%d</div>
    </div>
  </div>

  <div class="grid-main">
    <div class="section-card">
      <div class="section-title">
        <span>📜 Неизменяемая цепочка блоков (Ledger)</span>
        <span style="font-size:11px; color:var(--dim);">PoC / Zero-Fee</span>
      </div>
      <div style="max-height:40vh; overflow-y:auto;" id="blocks-container">
        <!-- Блоки -->
      </div>
    </div>

    <div class="section-card">
      <div class="section-title">
        <span>🛡️ Цифровой Нотариат и Защита Авторства</span>
        <span style="font-size:11px; color:var(--emerald);">Open Commons</span>
      </div>
      <div style="max-height:40vh; overflow-y:auto;" id="notary-container">
        <!-- Документы -->
      </div>
    </div>
  </div>

  <script>
    async function refreshData() {
      try {
        const resB = await fetch('/api/v1/erachain/blocks');
        const dataB = await resB.json();
        const bCont = document.getElementById('blocks-container');
        if (dataB.blocks && bCont) {
          bCont.innerHTML = dataB.blocks.slice(-6).reverse().map(function(b) {
            return '<div class="item-row">' +
              '<div style="display:flex; justify-content:space-between; color:var(--cyan); font-weight:700;">' +
                '<span>Блок #' + b.index + '</span>' +
                '<span style="color:var(--dim); font-size:10px;">' + new Date(b.timestamp*1000).toLocaleTimeString() + '</span>' +
              '</div>' +
              '<div style="color:var(--dim); font-size:10px;" class="mono">Хэш: ' + b.block_hash.substring(0, 24) + '...</div>' +
              '<div style="color:var(--text); margin-top:2px;">Транзакций: ' + b.transactions.length + ' | Форжер: ' + b.generator_address + '</div>' +
            '</div>';
          }).join('');
        }

        const resN = await fetch('/api/v1/erachain/notary/list');
        const dataN = await resN.json();
        const nCont = document.getElementById('notary-container');
        if (dataN.documents && nCont) {
          nCont.innerHTML = dataN.documents.map(function(d) {
            return '<div class="item-row">' +
              '<div style="display:flex; justify-content:space-between; color:var(--amber); font-weight:700;">' +
                '<span>[' + d.doc_type + '] ' + d.title + '</span>' +
                '<span style="color:var(--emerald);">' + d.license + '</span>' +
              '</div>' +
              '<div style="color:var(--dim); font-size:10px;" class="mono">SHA-256: ' + d.doc_hash.substring(0, 24) + '...</div>' +
              '<div style="color:var(--dim); margin-top:2px;">Автор: ' + (d.author_name || d.author_address) + ' | Блок #' + d.block_height + '</div>' +
            '</div>';
          }).join('');
        }
      } catch (e) {
        console.warn('Erachain refresh err:', e);
      }
    }
    refreshData();
    setInterval(refreshData, 3000);
  </script>
</body>
</html>`, info.NodeNumber, info.NodeNumber, info.Address, info.BlockHeight, info.TotalPersons, info.TotalNotarized, info.TotalAssets)

	w.Header().Set("Content-Type", "text/html; charset=utf-8")
	w.WriteHeader(http.StatusOK)
	_, _ = w.Write([]byte(html))
}
