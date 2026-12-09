// Package main — ledger.go: Распределенный реестр и состояние Erachain на Go.
// Обеспечивает строгий баланс, защиту от подделки истории, учет персон и цифровой нотариат.
package main

import (
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"sync"
	"time"
)

// ErachainLedger — главное состояние блокчейн-реестра
type ErachainLedger struct {
	mu            sync.RWMutex
	dataDir       string
	blocks        []Block
	persons       map[string]*Person                 // Address -> Person
	assets        map[string]*Asset                  // AssetKey -> Asset
	balances      map[string]map[string]float64      // Address -> AssetKey -> Balance
	notarizedDocs map[string]*NotarizedDocument      // DocHash -> Document
	dexOrders     map[string]*DexOrder               // OrderID -> Order
	trades        []DexTrade
	nonces        map[string]uint64                  // Address -> Nonce
}

// NewErachainLedger создает или загружает реестр из каталога
func NewErachainLedger(dataDir string, masterKey *KeyPair) (*ErachainLedger, error) {
	if err := os.MkdirAll(dataDir, 0755); err != nil {
		return nil, fmt.Errorf("failed to create dataDir: %w", err)
	}

	ledger := &ErachainLedger{
		dataDir:       dataDir,
		blocks:        make([]Block, 0),
		persons:       make(map[string]*Person),
		assets:        make(map[string]*Asset),
		balances:      make(map[string]map[string]float64),
		notarizedDocs: make(map[string]*NotarizedDocument),
		dexOrders:     make(map[string]*DexOrder),
		trades:        make([]DexTrade, 0),
		nonces:        make(map[string]uint64),
	}

	// Попытка загрузки существующего состояния
	stateFile := filepath.Join(dataDir, "state.json")
	if _, err := os.Stat(stateFile); err == nil {
		if err := ledger.loadState(stateFile); err == nil && len(ledger.blocks) > 0 {
			return ledger, nil
		}
	}

	// Инициализация Генезис-Блока #0 (Стартовый вариант дистрибутива)
	if err := ledger.initGenesis(masterKey); err != nil {
		return nil, fmt.Errorf("genesis init failed: %w", err)
	}

	return ledger, nil
}

// initGenesis создает блок #0 с Конституцией, Мастером #0 и начальными паями артели
func (l *ErachainLedger) initGenesis(masterKey *KeyPair) error {
	tNow := time.Now().Unix()

	// 1. Регистрация Мастера Артели #0 (Основатель ноды)
	masterPerson := &Person{
		Address:      masterKey.Address,
		PublicKey:    fmt.Sprintf("%x", masterKey.PublicKey),
		Name:         "Мастер Артели ПОТОК #0",
		Bio:          "Основатель узла #0 независимого доверенного реестра созидателей",
		Status:       StatusMasterCooperator,
		Reputation:   100.0,
		VouchesCount: 1,
		VouchedBy:    []string{masterKey.Address},
		RegisteredAt: tNow,
	}
	l.persons[masterKey.Address] = masterPerson

	// 2. Инициализация базовых учетных единиц вклада
	assets := []*Asset{
		{
			Key:         "LABOR_HOUR",
			Name:        "Трудовой Час Созидателя",
			Issuer:      masterKey.Address,
			TotalSupply: 100000.0,
			Decimals:    2,
			Description: "Учетная единица честного трудового вклада в открытое производство",
			CreatedAt:   tNow,
		},
		{
			Key:         "LIFETRAC_SHARE",
			Name:        "Пай Сборки Трактора LifeTrac V1",
			Issuer:      masterKey.Address,
			TotalSupply: 1000.0,
			Decimals:    0,
			Description: "Неделимый пай созидательного участия в выпуске открытой техники",
			CreatedAt:   tNow,
		},
		{
			Key:         "COOP_RUB",
			Name:        "Кооперативный Расчетный Рубль",
			Issuer:      masterKey.Address,
			TotalSupply: 1000000.0,
			Decimals:    2,
			Description: "Эквивалент безденежного клиринга взаимопомощи и компенсации затрат",
			CreatedAt:   tNow,
		},
	}

	for _, a := range assets {
		l.assets[a.Key] = a
	}

	// Начальные балансы на счете Мастера Артели
	l.setBalance(masterKey.Address, "LABOR_HOUR", 10000.0)
	l.setBalance(masterKey.Address, "LIFETRAC_SHARE", 100.0)
	l.setBalance(masterKey.Address, "COOP_RUB", 100000.0)

	// 3. Создание первой транзакции Генезиса
	genPayload, _ := json.Marshal(map[string]interface{}{
		"constitution": "Разум рождён не для вражды, а чтобы творить: открытая индустрия общего достояния.",
		"founder":      masterKey.Address,
		"node_number":  0,
		"assets":       []string{"LABOR_HOUR", "LIFETRAC_SHARE", "COOP_RUB"},
	})

	txGenesis := Transaction{
		TxHash:    HashBytes([]byte("GENESIS-BLOCK-0-POTOK")),
		Type:      TxGenesis,
		Sender:    masterKey.Address,
		PublicKey: fmt.Sprintf("%x", masterKey.PublicKey),
		Timestamp: tNow,
		Nonce:     1,
		Payload:   string(genPayload),
	}
	txGenesis.Signature = SignMessage(masterKey.PrivateKey, []byte(txGenesis.TxHash))

	// 4. Формирование блока #0
	genesisBlock := Block{
		Index:              0,
		Timestamp:          tNow,
		PrevHash:           "0000000000000000000000000000000000000000000000000000000000000000",
		MerkleRoot:         ComputeMerkleRoot([]string{txGenesis.TxHash}),
		Transactions:       []Transaction{txGenesis},
		GeneratorAddress:   masterKey.Address,
		GeneratorSignature: SignMessage(masterKey.PrivateKey, []byte(txGenesis.TxHash)),
	}
	genesisBlock.BlockHash = l.computeBlockHash(&genesisBlock)

	l.blocks = append(l.blocks, genesisBlock)
	return l.saveState()
}

// ApplyTransaction валидирует и применяет транзакцию к состоянию
func (l *ErachainLedger) ApplyTransaction(tx *Transaction, blockHeight int64) error {
	// 1. Проверка подписи отправителя (кроме генезиса)
	if tx.Type != TxGenesis {
		txData := fmt.Sprintf("%s:%s:%d:%d:%s", tx.Type, tx.Sender, tx.Timestamp, tx.Nonce, tx.Payload)
		expectedHash := HashBytes([]byte(txData))
		if tx.TxHash != expectedHash {
			return fmt.Errorf("tx hash mismatch: expected %s, got %s", expectedHash, tx.TxHash)
		}
		if !VerifySignature(tx.PublicKey, []byte(tx.TxHash), tx.Signature) {
			return errors.New("invalid transaction ed25519 signature")
		}
	}

	// 2. Диспетчеризация по типам транзакций
	switch tx.Type {
	case TxGenesis:
		return nil

	case TxRegisterPerson:
		var p Person
		if err := json.Unmarshal([]byte(tx.Payload), &p); err != nil {
			return fmt.Errorf("invalid person payload: %w", err)
		}
		if _, exists := l.persons[p.Address]; exists {
			return fmt.Errorf("person %s already registered", p.Address)
		}
		p.Status = StatusUnconfirmed
		p.Reputation = 10.0 // Начальная базовая репутация новичка
		p.VouchesCount = 0
		p.VouchedBy = []string{}
		p.RegisteredAt = tx.Timestamp
		l.persons[p.Address] = &p

	case TxVouchPerson:
		var v struct {
			TargetAddress string `json:"target_address"`
			Comment       string `json:"comment"`
		}
		if err := json.Unmarshal([]byte(tx.Payload), &v); err != nil {
			return err
		}
		voucher, okV := l.persons[tx.Sender]
		if !okV || voucher.Status == StatusUnconfirmed {
			return errors.New("only verified members can vouch for others")
		}
		target, okT := l.persons[v.TargetAddress]
		if !okT {
			return errors.New("target person not found")
		}
		// Проверка на повторное поручительство
		for _, prev := range target.VouchedBy {
			if prev == tx.Sender {
				return errors.New("already vouched by this member")
			}
		}
		target.VouchedBy = append(target.VouchedBy, tx.Sender)
		target.VouchesCount++
		target.Reputation = min(100.0, target.Reputation+15.0)
		if target.VouchesCount >= 1 && target.Status == StatusUnconfirmed {
			target.Status = StatusVerifiedCitizen
		}

	case TxIssueAsset:
		var a Asset
		if err := json.Unmarshal([]byte(tx.Payload), &a); err != nil {
			return err
		}
		if _, exists := l.assets[a.Key]; exists {
			return fmt.Errorf("asset %s already exists", a.Key)
		}
		a.Issuer = tx.Sender
		a.CreatedAt = tx.Timestamp
		l.assets[a.Key] = &a
		l.setBalance(tx.Sender, a.Key, a.TotalSupply)

	case TxTransferAsset:
		var tr struct {
			Recipient string  `json:"recipient"`
			AssetKey  string  `json:"asset_key"`
			Amount    float64 `json:"amount"`
			Comment   string  `json:"comment"`
		}
		if err := json.Unmarshal([]byte(tx.Payload), &tr); err != nil {
			return err
		}
		if tr.Amount <= 0 {
			return errors.New("transfer amount must be > 0")
		}
		if _, ok := l.assets[tr.AssetKey]; !ok {
			return fmt.Errorf("unknown asset %s", tr.AssetKey)
		}
		curBal := l.getBalance(tx.Sender, tr.AssetKey)
		if curBal < tr.Amount {
			return fmt.Errorf("insufficient balance for %s: have %.2f, need %.2f", tr.AssetKey, curBal, tr.Amount)
		}
		l.setBalance(tx.Sender, tr.AssetKey, curBal-tr.Amount)
		recBal := l.getBalance(tr.Recipient, tr.AssetKey)
		l.setBalance(tr.Recipient, tr.AssetKey, recBal+tr.Amount)

	case TxNotarizeDoc:
		var doc NotarizedDocument
		if err := json.Unmarshal([]byte(tx.Payload), &doc); err != nil {
			return err
		}
		if _, exists := l.notarizedDocs[doc.DocHash]; exists {
			return fmt.Errorf("document with hash %s already certified", doc.DocHash)
		}
		doc.AuthorAddress = tx.Sender
		doc.Timestamp = tx.Timestamp
		doc.BlockHeight = blockHeight
		doc.TxHash = tx.TxHash
		l.notarizedDocs[doc.DocHash] = &doc

		// Начисление репутации автору открытой разработки
		if p, ok := l.persons[tx.Sender]; ok {
			p.Reputation = min(100.0, p.Reputation+5.0)
		}

	case TxCreateDexOrder:
		var order DexOrder
		if err := json.Unmarshal([]byte(tx.Payload), &order); err != nil {
			return err
		}
		if order.HaveAmount <= 0 || order.WantAmount <= 0 {
			return errors.New("order amounts must be > 0")
		}
		curBal := l.getBalance(tx.Sender, order.HaveAsset)
		if curBal < order.HaveAmount {
			return errors.New("insufficient balance to place DEX order")
		}
		// Блокировка отдаваемого актива на время ордера
		l.setBalance(tx.Sender, order.HaveAsset, curBal-order.HaveAmount)
		order.ID = fmt.Sprintf("ORDER-%s-%d", tx.TxHash[:8], tx.Timestamp)
		order.Creator = tx.Sender
		order.Status = OrderOpen
		order.CreatedAt = tx.Timestamp
		l.dexOrders[order.ID] = &order

	case TxCancelDexOrder:
		var c struct {
			OrderID string `json:"order_id"`
		}
		if err := json.Unmarshal([]byte(tx.Payload), &c); err != nil {
			return err
		}
		order, ok := l.dexOrders[c.OrderID]
		if !ok || order.Status != OrderOpen {
			return errors.New("open order not found")
		}
		if order.Creator != tx.Sender {
			return errors.New("only creator can cancel order")
		}
		order.Status = OrderCancelled
		// Возврат замороженного актива
		bal := l.getBalance(order.Creator, order.HaveAsset)
		l.setBalance(order.Creator, order.HaveAsset, bal+order.HaveAmount)

	default:
		return fmt.Errorf("unknown transaction type: %s", tx.Type)
	}

	l.nonces[tx.Sender] = tx.Nonce
	return nil
}

// AddBlock добавляет новый блок к цепочке и применяет все транзакции
func (l *ErachainLedger) AddBlock(b *Block) error {
	l.mu.Lock()
	defer l.mu.Unlock()

	lastBlock := l.blocks[len(l.blocks)-1]
	if b.Index != lastBlock.Index+1 {
		return fmt.Errorf("invalid block index: expected %d, got %d", lastBlock.Index+1, b.Index)
	}
	if b.PrevHash != lastBlock.BlockHash {
		return fmt.Errorf("invalid prev_hash: expected %s, got %s", lastBlock.BlockHash, b.PrevHash)
	}
	calcHash := l.computeBlockHash(b)
	if b.BlockHash != calcHash {
		return fmt.Errorf("invalid block hash: expected %s, got %s", calcHash, b.BlockHash)
	}

	// Применение транзакций
	for i := range b.Transactions {
		if err := l.ApplyTransaction(&b.Transactions[i], b.Index); err != nil {
			return fmt.Errorf("tx %d failed: %w", i, err)
		}
	}

	l.blocks = append(l.blocks, *b)
	return l.saveState()
}

// computeBlockHash вычисляет итоговый хэш блока
func (l *ErachainLedger) computeBlockHash(b *Block) string {
	data := fmt.Sprintf("%d:%d:%s:%s:%s", b.Index, b.Timestamp, b.PrevHash, b.MerkleRoot, b.GeneratorAddress)
	return HashBytes([]byte(data))
}

func (l *ErachainLedger) getBalance(addr, asset string) float64 {
	if m, ok := l.balances[addr]; ok {
		return m[asset]
	}
	return 0.0
}

func (l *ErachainLedger) setBalance(addr, asset string, val float64) {
	if _, ok := l.balances[addr]; !ok {
		l.balances[addr] = make(map[string]float64)
	}
	l.balances[addr][asset] = val
}

// saveState сохраняет снимок блокчейна на диск
func (l *ErachainLedger) saveState() error {
	stateFile := filepath.Join(l.dataDir, "state.json")
	data, err := json.MarshalIndent(map[string]interface{}{
		"blocks_count": len(l.blocks),
		"blocks":       l.blocks,
		"persons":      l.persons,
		"assets":       l.assets,
		"balances":     l.balances,
		"notary":       l.notarizedDocs,
		"dex_orders":   l.dexOrders,
		"trades":       l.trades,
	}, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(stateFile, data, 0644)
}

// loadState восстанавливает состояние с диска
func (l *ErachainLedger) loadState(path string) error {
	bytes, err := os.ReadFile(path)
	if err != nil {
		return err
	}
	var dump struct {
		Blocks    []Block                        `json:"blocks"`
		Persons   map[string]*Person             `json:"persons"`
		Assets    map[string]*Asset              `json:"assets"`
		Balances  map[string]map[string]float64  `json:"balances"`
		Notary    map[string]*NotarizedDocument  `json:"notary"`
		DexOrders map[string]*DexOrder           `json:"dex_orders"`
		Trades    []DexTrade                     `json:"trades"`
	}
	if err := json.Unmarshal(bytes, &dump); err != nil {
		return err
	}
	l.blocks = dump.Blocks
	l.persons = dump.Persons
	l.assets = dump.Assets
	l.balances = dump.Balances
	l.notarizedDocs = dump.Notary
	l.dexOrders = dump.DexOrders
	l.trades = dump.Trades
	return nil
}
