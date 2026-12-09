// Package main — crypto.go: Криптографические примитивы COL-A (СОЛА на Go).
// Реализует подписи Ed25519, адресацию ERA..., хэширование SHA-256 и дерево Меркла.
package main

import (
	"crypto/ed25519"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"io"
	"os"
)

// KeyPair — связка открытого и закрытого ключей Ed25519
type KeyPair struct {
	PublicKey  ed25519.PublicKey
	PrivateKey ed25519.PrivateKey
	Address    string
}

// GenerateKeyPair генерирует новую ключевую пару Ed25519 и адрес реестра COL-A
func GenerateKeyPair() (*KeyPair, error) {
	pub, priv, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		return nil, fmt.Errorf("ed25519 generate failed: %w", err)
	}
	addr := AddressFromPubKey(pub)
	return &KeyPair{
		PublicKey:  pub,
		PrivateKey: priv,
		Address:    addr,
	}, nil
}

// KeyPairFromSeed восстанавливает ключевую пару из 32-байтного детерминированного сида
func KeyPairFromSeed(seed []byte) *KeyPair {
	h := sha256.Sum256(seed)
	priv := ed25519.NewKeyFromSeed(h[:])
	pub := priv.Public().(ed25519.PublicKey)
	return &KeyPair{
		PublicKey:  pub,
		PrivateKey: priv,
		Address:    AddressFromPubKey(pub),
	}
}

// AddressFromPubKey формирует канонический адрес реестра COL-A из публичного ключа
func AddressFromPubKey(pubKey []byte) string {
	h := sha256.Sum256(pubKey)
	// Префикс ERA + 24 символа hex от хэша публичного ключа
	return "ERA" + hex.EncodeToString(h[:12])
}

// SignMessage подписывает произвольное сообщение закрытым ключом Ed25519
func SignMessage(privKey ed25519.PrivateKey, msg []byte) string {
	sig := ed25519.Sign(privKey, msg)
	return hex.EncodeToString(sig)
}

// VerifySignature проверяет подпись открытым ключом Ed25519
func VerifySignature(pubKeyHex string, msg []byte, sigHex string) bool {
	pubBytes, err := hex.DecodeString(pubKeyHex)
	if err != nil || len(pubBytes) != ed25519.PublicKeySize {
		return false
	}
	sigBytes, err := hex.DecodeString(sigHex)
	if err != nil || len(sigBytes) != ed25519.SignatureSize {
		return false
	}
	return ed25519.Verify(pubBytes, msg, sigBytes)
}

// HashBytes возвращает hex-строку SHA-256 от массива байтов
func HashBytes(data []byte) string {
	h := sha256.Sum256(data)
	return hex.EncodeToString(h[:])
}

// HashFile возвращает SHA-256 хэш файла на диске (для чертежей, CAD и техкарт)
func HashFile(path string) (string, error) {
	f, err := os.Open(path)
	if err != nil {
		return "", err
	}
	defer f.Close()

	hasher := sha256.New()
	if _, err := io.Copy(hasher, f); err != nil {
		return "", err
	}
	return hex.EncodeToString(hasher.Sum(nil)), nil
}

// ComputeMerkleRoot вычисляет корень дерева Меркла для списка хэшей транзакций
func ComputeMerkleRoot(txHashes []string) string {
	if len(txHashes) == 0 {
		return "0000000000000000000000000000000000000000000000000000000000000000"
	}

	currentLevel := make([]string, len(txHashes))
	copy(currentLevel, txHashes)

	for len(currentLevel) > 1 {
		var nextLevel []string
		for i := 0; i < len(currentLevel); i += 2 {
			if i+1 < len(currentLevel) {
				combined := currentLevel[i] + currentLevel[i+1]
				nextLevel = append(nextLevel, HashBytes([]byte(combined)))
			} else {
				// Дублирование нечетного элемента
				combined := currentLevel[i] + currentLevel[i]
				nextLevel = append(nextLevel, HashBytes([]byte(combined)))
			}
		}
		currentLevel = nextLevel
	}

	return currentLevel[0]
}
