// Package main — types.go: Типы данных и структуры ядра COL-A (СОЛА на Go).
// Реализует независимый доверенный реестр для учета вклада, репутации,
// цифрового нотариата чертежей и безкомиссионного DEX-обмена.
package main

// TransactionType — тип транзакции COL-A (СОЛА)
type TransactionType string

const (
	TxGenesis          TransactionType = "GENESIS"            // Инициализация сообщества
	TxRegisterPerson   TransactionType = "REGISTER_PERSON"    // Регистрация персоны
	TxVouchPerson      TransactionType = "VOUCH_PERSON"       // Заверка / поручительство за участника
	TxIssueAsset       TransactionType = "ISSUE_ASSET"        // Выпуск учетной единицы / пая / трудочаса
	TxTransferAsset    TransactionType = "TRANSFER_ASSET"     // Безкомиссионный перевод актива
	TxNotarizeDoc      TransactionType = "NOTARIZE_DOC"       // Заверка авторства чертежа / CAD / файла
	TxCreateDexOrder   TransactionType = "CREATE_DEX_ORDER"   // Выставление заявки на встроенную биржу
	TxCancelDexOrder   TransactionType = "CANCEL_DEX_ORDER"   // Отмена заявки на бирже
	TxCastVote         TransactionType = "CAST_VOTE"          // Голосование в народном кворуме
)

// PersonStatus — статус подтверждения персоны сообществом
type PersonStatus string

const (
	StatusUnconfirmed      PersonStatus = "UNCONFIRMED"       // Зарегистрирован, ждет поручительства
	StatusVerifiedCitizen  PersonStatus = "VERIFIED_CITIZEN"  // Подтвержден 1+ доверенными участниками
	StatusMasterCooperator PersonStatus = "MASTER_COOPERATOR" // Основатель / Мастер артели
)

// Person — учетная запись реального участника (защита от ботов)
type Person struct {
	Address        string       `json:"address"`         // Уникальный Erachain-адрес (ERA...)
	PublicKey      string       `json:"public_key"`      // Открытый ключ Ed25519 (hex)
	Name           string       `json:"name"`            // ФИО / Позывной соратника
	Bio            string       `json:"bio"`             // Специализация, навыки, мастерская
	Status         PersonStatus `json:"status"`          // Статус в сообществе
	Reputation     float64      `json:"reputation"`      // Несгораемая репутация (0..100)
	VouchesCount   int          `json:"vouches_count"`   // Число поручительств
	VouchedBy      []string     `json:"vouched_by"`      // Адреса поручителей
	RegisteredAt   int64        `json:"registered_at"`   // Время регистрации (unix sec)
}

// Asset — учетная единица сообщества (без смарт-контрактов)
type Asset struct {
	Key          string  `json:"asset_key"`    // Символ (e.g. LABOR_HOUR, LIFETRAC_SHARE, COOP_RUB)
	Name         string  `json:"name"`         // Полное наименование
	Issuer       string  `json:"issuer"`       // Адрес эмитента (персона или артель)
	TotalSupply  float64 `json:"total_supply"` // Общий объем эмиссии
	Decimals     int     `json:"decimals"`     // Делимость (знаков после запятой)
	Description  string  `json:"description"`  // Назначение пая или единицы вклада
	CreatedAt    int64   `json:"created_at"`   // Время создания
}

// NotarizedDocument — цифровой отпечаток чертежа, CAD-модели или техкарты
type NotarizedDocument struct {
	DocHash        string `json:"doc_hash"`       // Криптографический хэш SHA-256 файла
	Title          string `json:"title"`          // Название узла / изделия / файла
	DocType        string `json:"doc_type"`       // CAD_DXF, CAD_STEP, TECH_MAP, AAS_PASSPORT
	AuthorAddress  string `json:"author_address"` // Адрес автора-создателя
	AuthorName     string `json:"author_name"`    // Имя автора
	License        string `json:"license"`        // Лицензия (CERN-OHL, CC-BY-SA, Open Commons)
	PayloadURI     string `json:"payload_uri"`    // Локальный путь или IPFS/GitBuilding ссылка
	Timestamp      int64  `json:"timestamp"`      // Точное время заверения
	BlockHeight    int64  `json:"block_height"`   // Номер блока, зафиксировавшего авторство
	TxHash         string `json:"tx_hash"`        // Хэш транзакции нотариата
}

// OrderStatus — статус биржевой заявки DEX
type OrderStatus string

const (
	OrderOpen      OrderStatus = "OPEN"
	OrderFilled    OrderStatus = "FILLED"
	OrderCancelled OrderStatus = "CANCELLED"
)

// DexOrder — заявка на прямой обмен учетными единицами (DEX)
type DexOrder struct {
	ID          string      `json:"order_id"`
	Creator     string      `json:"creator"`       // Адрес инициатора
	HaveAsset   string      `json:"have_asset"`    // Актив, который отдается
	HaveAmount  float64     `json:"have_amount"`   // Количество на отдачу
	WantAsset   string      `json:"want_asset"`    // Актив, который запрашивается
	WantAmount  float64     `json:"want_amount"`   // Количество к получению
	Status      OrderStatus `json:"status"`
	CreatedAt   int64       `json:"created_at"`
}

// DexTrade — факт совершенного прямого бартерного обмена
type DexTrade struct {
	TradeID     string  `json:"trade_id"`
	BuyOrderID  string  `json:"buy_order_id"`
	SellOrderID string  `json:"sell_order_id"`
	BuyerAddr   string  `json:"buyer_addr"`
	SellerAddr  string  `json:"seller_addr"`
	AssetA      string  `json:"asset_a"`
	AmountA     float64 `json:"amount_a"`
	AssetB      string  `json:"asset_b"`
	AmountB     float64 `json:"amount_b"`
	Timestamp   int64   `json:"timestamp"`
}

// Transaction — неделимое криптографическое действие в COL-A (СОЛА)
type Transaction struct {
	TxHash     string          `json:"tx_hash"`    // SHA-256 хэш транзакции
	Type       TransactionType `json:"type"`       // Тип транзакции
	Sender     string          `json:"sender"`     // Адрес отправителя (ERA...)
	PublicKey  string          `json:"public_key"` // Публичный ключ Ed25519 (hex)
	Signature  string          `json:"signature"`  // Подпись отправителя (hex)
	Timestamp  int64           `json:"timestamp"`  // Время создания (unix sec)
	Nonce      uint64          `json:"nonce"`      // Защита от повтора
	Payload    string          `json:"payload"`    // JSON-сериализованное тело операции
}

// Block — блок доверенного распределенного реестра COL-A (СОЛА)
type Block struct {
	Index              int64         `json:"index"`                // Порядковый номер (0 = Genesis)
	Timestamp          int64         `json:"timestamp"`            // Время форжинга
	PrevHash           string        `json:"prev_hash"`            // Хэш предыдущего блока
	MerkleRoot         string        `json:"merkle_root"`          // Корень дерева Меркла
	Transactions       []Transaction `json:"transactions"`         // Список транзакций блока
	GeneratorAddress   string        `json:"generator_address"`    // Адрес узла-создателя (Node 0..)
	GeneratorSignature string        `json:"generator_signature"`  // Подпись генератора блока
	BlockHash          string        `json:"block_hash"`           // Итоговый хэш блока
}

// NodeInfo — состояние узла для автообнаружения и P2P-синхронизации
type NodeInfo struct {
	NodeNumber       int      `json:"node_number"`        // Номер узла: 0 — Стартовая Мастер-нода
	IsGenesisNode    bool     `json:"is_genesis_node"`    // Флаг нулевого стартового варианта
	NodeID           string   `json:"node_id"`            // Уникальный ID экземпляра
	Address          string   `json:"address"`            // Адрес узла COL-A (ERA...)
	BlockHeight      int64    `json:"block_height"`       // Текущая высота блокчейна
	TotalPersons     int      `json:"total_persons"`      // Число верифицированных участников
	TotalAssets      int      `json:"total_assets"`       // Число зарегистрированных паев
	TotalNotarized   int      `json:"total_notarized"`    // Заверенных чертежей и документов
	OpenDexOrders    int      `json:"open_dex_orders"`    // Открытых заявок на бирже
	PeersCount       int      `json:"peers_count"`        // Подключенных соседних узлов
	PeerList         []string `json:"peer_list"`          // Список адресов соседей
	UptimeSec        int64    `json:"uptime_sec"`
}
