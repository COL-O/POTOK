package network

import (
	"testing"
)

func TestCommonsChainIntegrityAndAppend(t *testing.T) {
	chain := NewCommonsChain()
	if chain.BlocksCount() != 1 {
		t.Fatalf("expected 1 genesis block, got %d", chain.BlocksCount())
	}

	b1, err := chain.AppendBlock(
		RecordDiscovery,
		"Соратник Поток",
		"Решение трибологического уравнения шероховатости W-M 3D",
		"D=2.27, Sa=0.81 мкм",
		1,
		"CURIOSITY_TRIBOLOGY",
		"HDC-TRIBO-001",
	)
	if err != nil {
		t.Fatalf("append failed: %v", err)
	}

	if b1.Index != 1 {
		t.Errorf("expected block index 1, got %d", b1.Index)
	}

	b2, err := chain.AppendBlock(
		RecordHelpNeed,
		"Соратник Архитектор",
		"Нужен расчет фланца гидронасоса НШ-32",
		"Lifan 2V78F адаптер",
		0,
		"CURIOSITY_CAD_FLANGE",
		"HDC-CAD-002",
	)
	if err != nil {
		t.Fatalf("append failed: %v", err)
	}
	if b2.Index != 2 {
		t.Errorf("expected block index 2, got %d", b2.Index)
	}

	if err := chain.VerifyChain(); err != nil {
		t.Fatalf("chain verification failed: %v", err)
	}

	found := chain.SearchByCuriosity("CURIOSITY_TRIBOLOGY")
	if len(found) != 1 || found[0].Title != "Решение трибологического уравнения шероховатости W-M 3D" {
		t.Errorf("curiosity search failed: %+v", found)
	}
}

func TestP2POrganismNodeCooperation(t *testing.T) {
	node1 := NewP2POrganismNode("NODE-VARANASI-01", "Поток", "Смысловой интегратор", []string{"HDC-поиск", "Троичный вывод", "CAD-раскрой"})
	node2 := NewP2POrganismNode("NODE-ARHITEKTOR-02", "Архитектор", "Проектировщик форм", []string{"BIM-планирование", "BOM-граф"})

	// Взаимное подключение
	node1.ConnectPeer(node2.Self)
	node2.ConnectPeer(node1.Self)

	// Узел 1 совершает открытие благодаря исследованию/любопытству
	block, err := node1.BroadcastDiscovery(
		"Симметричное троичное округление без систематического дрейфа",
		"Алгоритм С.Л. Соболева для ЭВМ Сетунь-70",
		"CUR-SOBOLEV-01",
		"HDC-TERNARY-MATH",
	)
	if err != nil {
		t.Fatalf("broadcast discovery failed: %v", err)
	}

	if block.Author != "Поток" {
		t.Errorf("wrong block author: %s", block.Author)
	}

	// Синхронизация цепочки опыта на узел 2
	err = node2.SyncChainFromPeer(node1.Chain.blocks)
	if err != nil {
		t.Fatalf("sync failed: %v", err)
	}

	if node2.Chain.BlocksCount() != node1.Chain.BlocksCount() {
		t.Errorf("chain length mismatch after sync: %d vs %d", node2.Chain.BlocksCount(), node1.Chain.BlocksCount())
	}

	// Проверка сопоставления помощи
	node2.Self.Needs = append(node2.Self.Needs, "CAD-раскрой")
	node1.ConnectPeer(node2.Self)
	matches := node1.MatchAssistance()
	if len(matches) == 0 {
		t.Errorf("expected help match for CAD-раскрой, got none")
	}

	jsonDump, err := node1.DumpJSON()
	if err != nil || len(jsonDump) == 0 {
		t.Fatalf("dump json failed: %v", err)
	}
}
