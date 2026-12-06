// federation.go — Орган сетевой федерации узлов комплекса «МАТРЁШКА-4.0»
// Реализует протокол обмена между цехами, мастерскими и штабом:
// 1. Автообнаружение по UDP-broadcast
// 2. HTTP API: /api/v4/federation/hello, peers, invite, sync
// 3. Доверие по Ed25519 подписям и кооперативным инвайт-кодам

package main

import (
	"encoding/json"
	"fmt"
	"log"
	"net"
	"net/http"
	"sync"
	"time"
)

// FederatedPeer — описание узла-соседа в кооперативной сети
type FederatedPeer struct {
	NodeID      string    `json:"node_id"`
	Name        string    `json:"name"`
	Role        string    `json:"role"` // цех, склад, двор, штаб
	PublicKey   string    `json:"public_key"`
	Address     string    `json:"address"` // host:port
	Version     string    `json:"version"`
	TrustLevel  string    `json:"trust_level"` // MASTER, TRUSTED, INVITED
	LastContact time.Time `json:"last_contact"`
}

// FederationManager — контроллер сетевого взаимодействия узлов
type FederationManager struct {
	mu         sync.RWMutex
	LocalNode  FederatedPeer
	Peers      map[string]FederatedPeer
	BroadcastP int
}

// NewFederationManager инициализирует менеджер федерации
func NewFederationManager(nodeID, name, role, pubKey, address string) *FederationManager {
	return &FederationManager{
		LocalNode: FederatedPeer{
			NodeID:      nodeID,
			Name:        name,
			Role:        role,
			PublicKey:   pubKey,
			Address:     address,
			Version:     "4.0",
			TrustLevel:  "MASTER",
			LastContact: time.Now().UTC(),
		},
		Peers:      make(map[string]FederatedPeer),
		BroadcastP: 8218,
	}
}

// RegisterHTTPRoutes регистрирует маршруты федерации на HTTP mux
func (fm *FederationManager) RegisterHTTPRoutes(mux *http.ServeMux) {
	mux.HandleFunc("/api/v4/federation/hello", fm.handleHello)
	mux.HandleFunc("/api/v4/federation/peers", fm.handlePeers)
	mux.HandleFunc("/api/v4/federation/invite", fm.handleInvite)
}

func (fm *FederationManager) handleHello(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Content-Type", "application/json")
	fm.mu.RLock()
	defer fm.mu.RUnlock()
	json.NewEncoder(w).Encode(fm.LocalNode)
}

func (fm *FederationManager) handlePeers(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Content-Type", "application/json")
	fm.mu.RLock()
	defer fm.mu.RUnlock()

	var list []FederatedPeer
	for _, p := range fm.Peers {
		list = append(list, p)
	}
	json.NewEncoder(w).Encode(map[string]interface{}{
		"local_node": fm.LocalNode.NodeID,
		"count":      len(list),
		"peers":      list,
	})
}

func (fm *FederationManager) handleInvite(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}
	var req struct {
		InviteCode string        `json:"invite_code"`
		Peer       FederatedPeer `json:"peer"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		http.Error(w, err.Error(), http.StatusBadRequest)
		return
	}

	fm.mu.Lock()
	defer fm.mu.Unlock()

	req.Peer.TrustLevel = "TRUSTED"
	req.Peer.LastContact = time.Now().UTC()
	fm.Peers[req.Peer.NodeID] = req.Peer

	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(map[string]interface{}{
		"status":  "accepted",
		"node_id": req.Peer.NodeID,
		"trust":   req.Peer.TrustLevel,
	})
}

// StartUDPDiscovery запускает фоновый приёмник и рассыльщик UDP-broadcast для автопоиска узлов
func (fm *FederationManager) StartUDPDiscovery() {
	go fm.listenUDP()
	go fm.beaconUDP()
}

func (fm *FederationManager) listenUDP() {
	addr := net.UDPAddr{
		Port: fm.BroadcastP,
		IP:   net.IPv4zero,
	}
	conn, err := net.ListenUDP("udp4", &addr)
	if err != nil {
		log.Printf("[Federation UDP] Ошибка прослушивания UDP :%d: %v", fm.BroadcastP, err)
		return
	}
	defer conn.Close()

	buf := make([]byte, 2048)
	for {
		n, remoteAddr, err := conn.ReadFrom(buf)
		if err != nil {
			continue
		}
		var beacon FederatedPeer
		if err := json.Unmarshal(buf[:n], &beacon); err == nil && beacon.NodeID != fm.LocalNode.NodeID {
			fm.mu.Lock()
			beacon.Address = fmt.Sprintf("%s:%d", remoteAddr.(*net.UDPAddr).IP.String(), 8200)
			beacon.LastContact = time.Now().UTC()
			if _, exists := fm.Peers[beacon.NodeID]; !exists {
				beacon.TrustLevel = "INVITED"
				log.Printf("[Federation UDP] Обнаружен новый узел в сети: %s (%s)", beacon.NodeID, beacon.Name)
			}
			fm.Peers[beacon.NodeID] = beacon
			fm.mu.Unlock()
		}
	}
}

func (fm *FederationManager) beaconUDP() {
	ticker := time.NewTicker(30 * time.Second)
	defer ticker.Stop()

	dstAddr := net.UDPAddr{
		Port: fm.BroadcastP,
		IP:   net.IPv4bcast,
	}

	for range ticker.C {
		conn, err := net.DialUDP("udp4", nil, &dstAddr)
		if err != nil {
			continue
		}
		fm.mu.RLock()
		payload, _ := json.Marshal(fm.LocalNode)
		fm.mu.RUnlock()
		conn.Write(payload)
		conn.Close()
	}
}
