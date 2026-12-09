// Package cola — client.go: Go-клиент и библиотека взаимодействия с доверенным блокчейн-реестром COL-A (СОЛА).
// Предоставляет высокоуровневые методы для заверения чертежей, учета трудочасов и проверки статусов персон.
package cola

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"time"
)

// Client — легковесный HTTP-клиент к узлу COL-A (СОЛА)
type Client struct {
	BaseURL    string
	HTTPClient *http.Client
}

// NewClient создает экземпляр клиента
func NewClient(baseURL string) *Client {
	if baseURL == "" {
		baseURL = "http://127.0.0.1:9067"
	}
	return &Client{
		BaseURL: baseURL,
		HTTPClient: &http.Client{
			Timeout: 5 * time.Second,
		},
	}
}

// NodeStatus — статус узла COL-A (СОЛА)
type NodeStatus struct {
	Status string `json:"status"`
	Node   struct {
		NodeNumber     int    `json:"node_number"`
		IsGenesisNode  bool   `json:"is_genesis_node"`
		Address        string `json:"address"`
		BlockHeight    int64  `json:"block_height"`
		TotalPersons   int    `json:"total_persons"`
		TotalAssets    int    `json:"total_assets"`
		TotalNotarized int    `json:"total_notarized"`
	} `json:"node"`
}

// GetStatus запрашивает сводную информацию о блокчейне
func (c *Client) GetStatus() (*NodeStatus, error) {
	resp, err := c.HTTPClient.Get(c.BaseURL + "/api/v1/cola/status")
	if err != nil {
		// Fallback к legacy erachain
		resp, err = c.HTTPClient.Get(c.BaseURL + "/api/v1/erachain/status")
		if err != nil {
			return nil, err
		}
	}
	defer resp.Body.Close()

	var st NodeStatus
	if err := json.NewDecoder(resp.Body).Decode(&st); err != nil {
		return nil, err
	}
	return &st, nil
}

// NotarizeDocument регистрирует цифровой отпечаток чертежа или техкарты в неизменяемом реестре COL-A (СОЛА)
func (c *Client) NotarizeDocument(docHash, title, docType, authorName, license, payloadURI string) (string, error) {
	reqBody, _ := json.Marshal(map[string]string{
		"doc_hash":    docHash,
		"title":       title,
		"doc_type":    docType,
		"author_name": authorName,
		"license":     license,
		"payload_uri": payloadURI,
	})

	resp, err := c.HTTPClient.Post(c.BaseURL+"/api/v1/cola/notary/certify", "application/json", bytes.NewBuffer(reqBody))
	if err != nil {
		resp, err = c.HTTPClient.Post(c.BaseURL+"/api/v1/erachain/notary/certify", "application/json", bytes.NewBuffer(reqBody))
		if err != nil {
			return "", err
		}
	}
	defer resp.Body.Close()

	var res struct {
		Status  string `json:"status"`
		TxHash  string `json:"tx_hash"`
		Message string `json:"message"`
	}
	if err := json.NewDecoder(resp.Body).Decode(&res); err != nil {
		return "", err
	}
	if res.Status != "OK" {
		return "", fmt.Errorf("notarize failed: %s", res.Message)
	}
	return res.TxHash, nil
}

// NotarizeFile вычисляет хэш SHA-256 файла на диске и регистрирует его авторство
func (c *Client) NotarizeFile(filePath, title, docType, authorName, license string) (string, string, error) {
	f, err := os.Open(filePath)
	if err != nil {
		return "", "", err
	}
	defer f.Close()

	h := sha256.New()
	if _, err := io.Copy(h, f); err != nil {
		return "", "", err
	}
	docHash := hex.EncodeToString(h.Sum(nil))

	txHash, err := c.NotarizeDocument(docHash, title, docType, authorName, license, filePath)
	return docHash, txHash, err
}

// VerifyDocument проверяет наличие цифрового отпечатка в реестре
func (c *Client) VerifyDocument(docHash string) (bool, map[string]interface{}, error) {
	resp, err := c.HTTPClient.Get(fmt.Sprintf("%s/api/v1/erachain/notary/%s", c.BaseURL, docHash))
	if err != nil {
		return false, nil, err
	}
	defer resp.Body.Close()

	if resp.StatusCode == http.StatusNotFound {
		return false, nil, nil
	}

	var res struct {
		Status   string                 `json:"status"`
		Document map[string]interface{} `json:"document"`
	}
	if err := json.NewDecoder(resp.Body).Decode(&res); err != nil {
		return false, nil, err
	}
	return res.Status == "VERIFIED", res.Document, nil
}
