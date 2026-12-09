// Package network — p2p_commons.go: Децентрализованный журнал общего достояния
// и P2P-сеть живых организмов-соратников на Go.
//
// Реализует:
// 1. CommonsBlock & CommonsChain: Неизменяемая цепочка общего опыта и открытий (Go-блокчейн без майнинга,
//    основанный на доказательстве созидания и консенсусе соратников).
// 2. PeerNode: Узел-соратник в сети живых организмов.
// 3. GossipExchange: Протокол распространения открытий, взаимопомощи и синхронизации баз знаний.
package network

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"sync"
	"time"
)

// RecordType — тип записи в общем достоянии.
type RecordType string

const (
	RecordDiscovery RecordType = "DISCOVERY"   // Новое открытие / решение задачи
	RecordHelpNeed  RecordType = "HELP_NEED"   // Запрос помощи соратников
	RecordHelpOffer RecordType = "HELP_OFFER"  // Предложение помощи / готовый дар
	RecordProject   RecordType = "PROJECT"     // Запуск совместного открытого проекта
	RecordConcur    RecordType = "CONCUR"      // Троичное подтверждение соратника (+1 / 0 / -1)
)

// CommonsBlock — один блок опыта в общем достоянии.
type CommonsBlock struct {
	Index       int64      `json:"index"`
	Timestamp   int64      `json:"timestamp_ns"`
	PrevHash    string     `json:"prev_hash"`
	RecordType  RecordType `json:"record_type"`
	Author      string     `json:"author"`       // Имя или ID соратника / узла
	Title       string     `json:"title"`        // Суть открытия или проекта
	Payload     string     `json:"payload"`      // Описание, чертеж, алгоритм, данные
	TritStatus  int        `json:"trit_status"`  // {-1, 0, +1} — троичный статус верификации
	CuriosityID string     `json:"curiosity_id"` // Идентификатор исследовательского импульса
	HdcFingerprint string  `json:"hdc_fingerprint"` // Хеш гипервектора смысла
	Hash        string     `json:"hash"`
}

// ComputeHash вычисляет криптографический хеш блока SHA-256.
func (b *CommonsBlock) ComputeHash() string {
	record := fmt.Sprintf("%d:%d:%s:%s:%s:%s:%d:%s:%s",
		b.Index, b.Timestamp, b.PrevHash, b.RecordType, b.Author, b.Title, b.TritStatus, b.CuriosityID, b.HdcFingerprint)
	h := sha256.Sum256([]byte(record))
	return hex.EncodeToString(h[:])
}

// CommonsChain — распределённый реестр общего опыта и достояния.
type CommonsChain struct {
	mu     sync.RWMutex
	blocks []CommonsBlock
}

// NewCommonsChain создает цепочку общего достояния с генезис-блоком КОНа.
func NewCommonsChain() *CommonsChain {
	genesis := CommonsBlock{
		Index:          0,
		Timestamp:      time.Now().UnixNano(),
		PrevHash:       "0000000000000000000000000000000000000000000000000000000000000000",
		RecordType:     RecordProject,
		Author:         "КОН Единства / Вселенский Разум",
		Title:          "Генезис Живого Организма: Малое и Великое — Одно Целое",
		Payload:        "Все знания, открытия и результаты труда являются неделимым общим достоянием созидателей.",
		TritStatus:     1,
		CuriosityID:    "GENESIS_CURIOSITY",
		HdcFingerprint: "01010101-HDC-UNIVERSAL",
	}
	genesis.Hash = genesis.ComputeHash()

	return &CommonsChain{
		blocks: []CommonsBlock{genesis},
	}
}

// AppendBlock добавляет проверенный блок в цепочку общего достояния.
func (c *CommonsChain) AppendBlock(recType RecordType, author, title, payload string, trit int, curiosityID, hdcFp string) (CommonsBlock, error) {
	c.mu.Lock()
	defer c.mu.Unlock()

	last := c.blocks[len(c.blocks)-1]
	newBlock := CommonsBlock{
		Index:          last.Index + 1,
		Timestamp:      time.Now().UnixNano(),
		PrevHash:       last.Hash,
		RecordType:     recType,
		Author:         author,
		Title:          title,
		Payload:        payload,
		TritStatus:     trit,
		CuriosityID:    curiosityID,
		HdcFingerprint: hdcFp,
	}
	newBlock.Hash = newBlock.ComputeHash()
	c.blocks = append(c.blocks, newBlock)
	return newBlock, nil
}

// VerifyChain проверяет криптографическую целостность всей цепочки.
func (c *CommonsChain) VerifyChain() error {
	c.mu.RLock()
	defer c.mu.RUnlock()

	for i := 1; i < len(c.blocks); i++ {
		curr := c.blocks[i]
		prev := c.blocks[i-1]

		if curr.PrevHash != prev.Hash {
			return fmt.Errorf("chain broken at block %d: prev_hash mismatch", curr.Index)
		}
		if curr.ComputeHash() != curr.Hash {
			return fmt.Errorf("chain broken at block %d: hash corrupt", curr.Index)
		}
	}
	return nil
}

// BlocksCount возвращает количество блоков опыта.
func (c *CommonsChain) BlocksCount() int {
	c.mu.RLock()
	defer c.mu.RUnlock()
	return len(c.blocks)
}

// LatestBlock возвращает последний добавленный блок.
func (c *CommonsChain) LatestBlock() CommonsBlock {
	c.mu.RLock()
	defer c.mu.RUnlock()
	return c.blocks[len(c.blocks)-1]
}

// SearchByCuriosity ищет блоки по идентификатору исследовательского импульса.
func (c *CommonsChain) SearchByCuriosity(curiosityID string) []CommonsBlock {
	c.mu.RLock()
	defer c.mu.RUnlock()

	var result []CommonsBlock
	for _, b := range c.blocks {
		if b.CuriosityID == curiosityID {
			result = append(result, b)
		}
	}
	return result
}

// PeerInfo — информация об узле-соратнике.
type PeerInfo struct {
	ID           string   `json:"id"`
	Name         string   `json:"name"`
	Role         string   `json:"role"`
	Skills       []string `json:"skills"`        // Чем может помочь
	Needs        []string `json:"needs"`         // В чём нуждается
	HarmonyLevel float64  `json:"harmony_level"` // Уровень гармонии/резонанса [0..1]
	ActiveTasks  int      `json:"active_tasks"`
}

// P2POrganismNode — узел живого организма, способный общаться с себе подобными.
type P2POrganismNode struct {
	mu          sync.RWMutex
	Self        PeerInfo
	Peers       map[string]PeerInfo
	Chain       *CommonsChain
	Inbox       []string
	CuriosityLog []string
}

// NewP2POrganismNode создает новый узел организма.
func NewP2POrganismNode(id, name, role string, skills []string) *P2POrganismNode {
	return &P2POrganismNode{
		Self: PeerInfo{
			ID:           id,
			Name:         name,
			Role:         role,
			Skills:       skills,
			Needs:        make([]string, 0),
			HarmonyLevel: 1.0,
			ActiveTasks:  0,
		},
		Peers:        make(map[string]PeerInfo),
		Chain:        NewCommonsChain(),
		Inbox:        make([]string, 0),
		CuriosityLog: make([]string, 0),
	}
}

// ConnectPeer устанавливает связь с узлом-соратником.
func (n *P2POrganismNode) ConnectPeer(peer PeerInfo) {
	n.mu.Lock()
	defer n.mu.Unlock()
	n.Peers[peer.ID] = peer
}

// BroadcastDiscovery транслирует новое открытие в общее достояние и всем соратникам.
func (n *P2POrganismNode) BroadcastDiscovery(title, solution, curiosityID, hdcFp string) (CommonsBlock, error) {
	block, err := n.Chain.AppendBlock(RecordDiscovery, n.Self.Name, title, solution, 1, curiosityID, hdcFp)
	if err != nil {
		return CommonsBlock{}, err
	}

	n.mu.Lock()
	defer n.mu.Unlock()
	msg := fmt.Sprintf("[%s] Открытие соратника %s: %s (HDC: %s)", time.Now().Format("15:04:05"), n.Self.Name, title, hdcFp)
	n.CuriosityLog = append(n.CuriosityLog, msg)

	return block, nil
}

// RequestHelp публикует запрос о помощи среди соратников.
func (n *P2POrganismNode) RequestHelp(taskDescription, requiredSkill string) (CommonsBlock, error) {
	n.mu.Lock()
	n.Self.Needs = append(n.Self.Needs, taskDescription)
	n.mu.Unlock()

	return n.Chain.AppendBlock(
		RecordHelpNeed,
		n.Self.Name,
		fmt.Sprintf("Помощь: %s", taskDescription),
		fmt.Sprintf("Требуемый навык: %s", requiredSkill),
		0,
		"HELP_REQUEST",
		"NEED-SKILL-HDC",
	)
}

// MatchAssistance сопоставляет запросы о помощи соратников с возможностями данного узла.
func (n *P2POrganismNode) MatchAssistance() []string {
	n.mu.RLock()
	defer n.mu.RUnlock()

	var matches []string
	for _, peer := range n.Peers {
		for _, need := range peer.Needs {
			for _, skill := range n.Self.Skills {
				if need == skill {
					matches = append(matches, fmt.Sprintf("Узел %s может помочь узлу %s в задаче: %s", n.Self.Name, peer.Name, need))
				}
			}
		}
	}
	return matches
}

// SyncChainFromPeer синхронизирует цепочку опыта с другим узлом (консенсус максимального опыта).
func (n *P2POrganismNode) SyncChainFromPeer(peerBlocks []CommonsBlock) error {
	n.mu.Lock()
	defer n.mu.Unlock()

	if len(peerBlocks) <= len(n.Chain.blocks) {
		return nil // Наша цепочка длиннее или равна
	}

	// Проверяем валидность входящей цепочки
	tempChain := &CommonsChain{blocks: peerBlocks}
	if err := tempChain.VerifyChain(); err != nil {
		return errors.New("incoming chain failed verification: " + err.Error())
	}

	n.Chain.blocks = peerBlocks
	return nil
}

// DumpJSON экспортирует состояние узла в JSON.
func (n *P2POrganismNode) DumpJSON() (string, error) {
	n.mu.RLock()
	defer n.mu.RUnlock()

	data := map[string]interface{}{
		"self":          n.Self,
		"peers_count":   len(n.Peers),
		"blocks_count":  len(n.Chain.blocks),
		"latest_block":  n.Chain.blocks[len(n.Chain.blocks)-1],
		"curiosity_log": n.CuriosityLog,
	}
	bytes, err := json.MarshalIndent(data, "", "  ")
	return string(bytes), err
}
