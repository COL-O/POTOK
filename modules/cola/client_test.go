package cola

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"
)

func TestColaClientStatusAndNotary(t *testing.T) {
	// Mock HTTP server
	ts := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/api/v1/cola/status", "/api/v1/erachain/status":
			w.Header().Set("Content-Type", "application/json")
			_ = json.NewEncoder(w).Encode(map[string]interface{}{
				"status": "OK",
				"node": map[string]interface{}{
					"node_number":     0,
					"is_genesis_node":  true,
					"address":          "ERA123456789",
					"block_height":    42,
					"total_persons":   15,
					"total_assets":    3,
					"total_notarized": 108,
				},
			})

		case "/api/v1/cola/notary/certify", "/api/v1/erachain/notary/certify":
			w.Header().Set("Content-Type", "application/json")
			_ = json.NewEncoder(w).Encode(map[string]interface{}{
				"status":  "OK",
				"tx_hash": "tx_mock_hash_12345",
				"message": "Certified",
			})

		case "/api/v1/cola/notary/dummy_hash", "/api/v1/erachain/notary/dummy_hash":
			w.Header().Set("Content-Type", "application/json")
			_ = json.NewEncoder(w).Encode(map[string]interface{}{
				"status": "VERIFIED",
				"document": map[string]interface{}{
					"doc_hash": "dummy_hash",
					"title":    "Mock Drawing",
				},
			})

		default:
			http.NotFound(w, r)
		}
	}))
	defer ts.Close()

	client := NewClient(ts.URL)

	st, err := client.GetStatus()
	if err != nil {
		t.Fatalf("GetStatus failed: %v", err)
	}
	if st.Node.BlockHeight != 42 || !st.Node.IsGenesisNode {
		t.Fatalf("Unexpected status: %+v", st)
	}

	txHash, err := client.NotarizeDocument("dummy_hash", "Mock Drawing", "CAD_DXF", "Artel", "CERN-OHL", "")
	if err != nil || txHash != "tx_mock_hash_12345" {
		t.Fatalf("NotarizeDocument failed: %v, tx: %s", err, txHash)
	}

	verified, doc, err := client.VerifyDocument("dummy_hash")
	if err != nil || !verified || doc["title"] != "Mock Drawing" {
		t.Fatalf("VerifyDocument failed: %v, verified: %v", err, verified)
	}
}
