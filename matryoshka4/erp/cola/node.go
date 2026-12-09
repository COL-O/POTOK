// Package main — node.go: Движок сетевого узла и P2P-синхронизации COL-A (СОЛА на Go).
// Реализует поддержку Ноды #0 (Стартовая основа) и подключение ведомых узлов мастерских.
package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"log"
	"net/http"
	"sync"
	"time"
)

// ColaNode — узел независимой сети созидателей
type ColaNode struct {
	mu           sync.RWMutex
	NodeNumber   int               // 0 — Стартовая Мастер-нода
	NodeID       string            // Уникальный ID экземпляра
	KeyPair      *KeyPair          // Ключи узла
	Ledger       *ColaLedger   // Распределенный реестр
	Mempool      []Transaction     // Неподтвержденные транзакции
	Peers        map[string]string // PeerAddress -> URL (e.g. http://192.168.1.50:9067)
	StartTime    time.Time
	stopChan     chan struct{}
}

// NewColaNode инициализирует узел
func NewColaNode(nodeNum int, keyPair *KeyPair, ledger *ColaLedger) *ColaNode {
	return &ColaNode{
		NodeNumber: nodeNum,
		NodeID:     fmt.Sprintf("NODE-%d-%s", nodeNum, keyPair.Address[3:9]),
		KeyPair:    keyPair,
		Ledger:     ledger,
		Mempool:    make([]Transaction, 0),
		Peers:      make(map[string]string),
		StartTime:  time.Now(),
		stopChan:   make(chan struct{}),
	}
}

// Start запускает фоновый форжинг блоков и сведение биржи DEX
func (n *ColaNode) Start() {
	log.Printf("[COL-A Node #%d] Узел запущен. Адрес: %s | Генезис: %v", n.NodeNumber, n.KeyPair.Address, n.NodeNumber == 0)

	// Цикл форжинга блоков каждые 4 секунды (при наличии транзакций в мемпуле)
	go func() {
		ticker := time.NewTicker(4 * time.Second)
		defer ticker.Stop()

		for {
			select {
			case <-n.stopChan:
				return
			case <-ticker.C:
				n.forgeBlockIfPending()
				// Сведение встречных заявок DEX
				n.Ledger.MatchOrders()
			}
		}
	}()
}

// Stop останавливает фоновые процессы узла
func (n *ColaNode) Stop() {
	close(n.stopChan)
}

// SubmitTransaction добавляет новую транзакцию в мемпул после первичной валидации
func (n *ColaNode) SubmitTransaction(tx Transaction) error {
	n.mu.Lock()
	defer n.mu.Unlock()

	// Проверка подписи
	if tx.Type != TxGenesis {
		txData := fmt.Sprintf("%s:%s:%d:%d:%s", tx.Type, tx.Sender, tx.Timestamp, tx.Nonce, tx.Payload)
		expectedHash := HashBytes([]byte(txData))
		if tx.TxHash != expectedHash {
			return fmt.Errorf("tx hash invalid: expected %s, got %s", expectedHash, tx.TxHash)
		}
		if !VerifySignature(tx.PublicKey, []byte(tx.TxHash), tx.Signature) {
			return fmt.Errorf("invalid signature on transaction %s", tx.TxHash)
		}
	}

	// Защита от дублей в мемпуле
	for _, pending := range n.Mempool {
		if pending.TxHash == tx.TxHash {
			return nil // Уже в мемпуле
		}
	}

	n.Mempool = append(n.Mempool, tx)
	log.Printf("[COL-A Mempool] Принята транзакция %s (Тип: %s, От: %s)", tx.TxHash[:8], tx.Type, tx.Sender)

	// Рассылка соседям по P2P Gossip
	go n.broadcastTx(tx)
	return nil
}

// forgeBlockIfPending собирает транзакции из мемпула в новый блок
func (n *ColaNode) forgeBlockIfPending() {
	n.mu.Lock()
	defer n.mu.Unlock()

	if len(n.Mempool) == 0 {
		return
	}

	n.Ledger.mu.RLock()
	lastBlock := n.Ledger.blocks[len(n.Ledger.blocks)-1]
	newIndex := lastBlock.Index + 1
	prevHash := lastBlock.BlockHash
	n.Ledger.mu.RUnlock()

	// Берем до 50 транзакций
	limit := 50
	if len(n.Mempool) < limit {
		limit = len(n.Mempool)
	}
	batch := make([]Transaction, limit)
	copy(batch, n.Mempool[:limit])

	var txHashes []string
	for _, tx := range batch {
		txHashes = append(txHashes, tx.TxHash)
	}

	tNow := time.Now().Unix()
	merkleRoot := ComputeMerkleRoot(txHashes)
	signMsg := fmt.Sprintf("%d:%d:%s:%s:%s", newIndex, tNow, prevHash, merkleRoot, n.KeyPair.Address)

	newBlock := &Block{
		Index:              newIndex,
		Timestamp:          tNow,
		PrevHash:           prevHash,
		MerkleRoot:         merkleRoot,
		Transactions:       batch,
		GeneratorAddress:   n.KeyPair.Address,
		GeneratorSignature: SignMessage(n.KeyPair.PrivateKey, []byte(signMsg)),
	}
	newBlock.BlockHash = n.Ledger.computeBlockHash(newBlock)

	if err := n.Ledger.AddBlock(newBlock); err != nil {
		log.Printf("[COL-A Forge Error] Ошибка добавления блока #%d: %v", newIndex, err)
		return
	}

	// Удаление включенных транзакций из мемпула
	n.Mempool = n.Mempool[limit:]
	log.Printf("[COL-A Block #%d] Сформирован блок! Транзакций: %d | Хэш: %s", newIndex, len(batch), newBlock.BlockHash[:12])

	// Рассылка нового блока в сеть
	go n.broadcastBlock(*newBlock)
}

// broadcastTx рассылает транзакцию всем известным соседям
func (n *ColaNode) broadcastTx(tx Transaction) {
	n.mu.RLock()
	peers := make([]string, 0, len(n.Peers))
	for _, u := range n.Peers {
		peers = append(peers, u)
	}
	n.mu.RUnlock()

	body, _ := json.Marshal(tx)
	client := &http.Client{Timeout: 2 * time.Second}
	for _, p := range peers {
		url := fmt.Sprintf("%s/api/v1/cola/p2p/tx", p)
		go func(u string) {
			_, _ = client.Post(u, "application/json", bytes.NewBuffer(body))
		}(url)
	}
}

// broadcastBlock рассылает блок соседям
func (n *ColaNode) broadcastBlock(b Block) {
	n.mu.RLock()
	peers := make([]string, 0, len(n.Peers))
	for _, u := range n.Peers {
		peers = append(peers, u)
	}
	n.mu.RUnlock()

	body, _ := json.Marshal(b)
	client := &http.Client{Timeout: 3 * time.Second}
	for _, p := range peers {
		url := fmt.Sprintf("%s/api/v1/cola/p2p/block", p)
		go func(u string) {
			_, _ = client.Post(u, "application/json", bytes.NewBuffer(body))
		}(url)
	}
}

// AddPeer регистрирует адрес соседнего узла и запрашивает синхронизацию
func (n *ColaNode) AddPeer(peerURL string) error {
	n.mu.Lock()
	n.Peers[peerURL] = peerURL
	n.mu.Unlock()

	// Запрос статуса соседа и синхронизация блоков
	go n.syncWithPeer(peerURL)
	return nil
}

// syncWithPeer скачивает недостающие блоки с соседа
func (n *ColaNode) syncWithPeer(peerURL string) {
	client := &http.Client{Timeout: 5 * time.Second}
	resp, err := client.Get(fmt.Sprintf("%s/api/v1/cola/status", peerURL))
	if err != nil {
		// Fallback для совместимости
		resp, err = client.Get(fmt.Sprintf("%s/api/v1/erachain/status", peerURL))
		if err != nil {
			return
		}
	}
	defer resp.Body.Close()

	var remoteInfo NodeInfo
	if err := json.NewDecoder(resp.Body).Decode(&remoteInfo); err != nil {
		return
	}

	n.Ledger.mu.RLock()
	myHeight := int64(len(n.Ledger.blocks) - 1)
	n.Ledger.mu.RUnlock()

	if remoteInfo.BlockHeight > myHeight {
		log.Printf("[COL-A Sync] Сосед %s имеет высоту %d (наша: %d). Синхронизация...", peerURL, remoteInfo.BlockHeight, myHeight)
		// Скачивание блоков
		blocksResp, err := client.Get(fmt.Sprintf("%s/api/v1/cola/blocks?from=%d", peerURL, myHeight+1))
		if err != nil {
			blocksResp, err = client.Get(fmt.Sprintf("%s/api/v1/erachain/blocks?from=%d", peerURL, myHeight+1))
			if err != nil {
				return
			}
		}
		defer blocksResp.Body.Close()

		var newBlocks []Block
		if err := json.NewDecoder(blocksResp.Body).Decode(&newBlocks); err == nil {
			for i := range newBlocks {
				_ = n.Ledger.AddBlock(&newBlocks[i])
			}
		}
	}
}

// GetInfo возвращает сводную статистику узла
func (n *ColaNode) GetInfo() NodeInfo {
	n.mu.RLock()
	defer n.mu.RUnlock()

	n.Ledger.mu.RLock()
	defer n.Ledger.mu.RUnlock()

	peerList := make([]string, 0, len(n.Peers))
	for p := range n.Peers {
		peerList = append(peerList, p)
	}

	openOrders := 0
	for _, o := range n.Ledger.dexOrders {
		if o.Status == OrderOpen {
			openOrders++
		}
	}

	return NodeInfo{
		NodeNumber:     n.NodeNumber,
		IsGenesisNode:  n.NodeNumber == 0,
		NodeID:         n.NodeID,
		Address:        n.KeyPair.Address,
		BlockHeight:    int64(len(n.Ledger.blocks) - 1),
		TotalPersons:   len(n.Ledger.persons),
		TotalAssets:    len(n.Ledger.assets),
		TotalNotarized: len(n.Ledger.notarizedDocs),
		OpenDexOrders:  openOrders,
		PeersCount:     len(n.Peers),
		PeerList:       peerList,
		UptimeSec:      int64(time.Since(n.StartTime).Seconds()),
	}
}

// GetMempool возвращает список транзакций в текущем мемпуле
func (n *ColaNode) GetMempool() []Transaction {
	n.mu.RLock()
	defer n.mu.RUnlock()
	res := make([]Transaction, len(n.Mempool))
	copy(res, n.Mempool)
	return res
}

