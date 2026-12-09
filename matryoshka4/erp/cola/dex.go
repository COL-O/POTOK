// Package main — dex.go: Встроенная децентрализованная биржа прямого обмена (DEX).
// Обеспечивает сведение встречных заявок на паи, трудочасы и сертификаты без посредников и комиссий.
package main

import (
	"fmt"
	"math"
	"sort"
	"time"
)

// MatchOrders сканирует открытые заявки и совершает атомарный обмен при совпадении условий
func (l *ColaLedger) MatchOrders() []DexTrade {
	l.mu.Lock()
	defer l.mu.Unlock()

	var newTrades []DexTrade

	orders := make([]*DexOrder, 0)
	for _, o := range l.dexOrders {
		if o.Status == OrderOpen {
			orders = append(orders, o)
		}
	}
	sort.Slice(orders, func(i, j int) bool {
		if orders[i].CreatedAt == orders[j].CreatedAt {
			return orders[i].ID < orders[j].ID
		}
		return orders[i].CreatedAt < orders[j].CreatedAt
	})

	for i := 0; i < len(orders); i++ {
		orderA := orders[i]
		if orderA.Status != OrderOpen {
			continue
		}

		for j := i + 1; j < len(orders); j++ {
			orderB := orders[j]
			if orderB.Status != OrderOpen {
				continue
			}

			// Проверка встречности активов (A дает X, хочет Y; B дает Y, хочет X)
			if orderA.HaveAsset == orderB.WantAsset && orderA.WantAsset == orderB.HaveAsset {
				// Проверка курса обмена (ценовое пересечение)
				rateA := orderA.WantAmount / orderA.HaveAmount
				rateB := orderB.HaveAmount / orderB.WantAmount

				if rateB >= rateA*(1.0-1e-6) {
					// Исполнение сделки на меньший доступный объем
					execAmountA := math.Min(orderA.HaveAmount, orderB.WantAmount)
					execAmountB := execAmountA * rateA

					if execAmountB <= orderB.HaveAmount {
						tradeID := fmt.Sprintf("TRADE-%s-%s-%d", orderA.ID[:8], orderB.ID[:8], time.Now().UnixNano())
						trade := DexTrade{
							TradeID:     tradeID,
							BuyOrderID:  orderA.ID,
							SellOrderID: orderB.ID,
							BuyerAddr:   orderA.Creator,
							SellerAddr:  orderB.Creator,
							AssetA:      orderA.HaveAsset,
							AmountA:     execAmountA,
							AssetB:      orderA.WantAsset,
							AmountB:     execAmountB,
							Timestamp:   time.Now().Unix(),
						}

						// Зачисление целевых активов (исходные уже заморожены в ledger)
						balA := l.getBalance(orderA.Creator, orderA.WantAsset)
						l.setBalance(orderA.Creator, orderA.WantAsset, balA+execAmountB)

						balB := l.getBalance(orderB.Creator, orderB.WantAsset)
						l.setBalance(orderB.Creator, orderB.WantAsset, balB+execAmountA)

						// Обновление объемов и статусов ордеров
						orderA.HaveAmount -= execAmountA
						orderA.WantAmount -= execAmountB
						if orderA.HaveAmount <= 1e-6 {
							orderA.Status = OrderFilled
						}

						orderB.HaveAmount -= execAmountB
						orderB.WantAmount -= execAmountA
						if orderB.HaveAmount <= 1e-6 {
							orderB.Status = OrderFilled
						}

						l.trades = append(l.trades, trade)
						newTrades = append(newTrades, trade)
					}
				}
			}
		}
	}

	if len(newTrades) > 0 {
		_ = l.saveState()
	}

	return newTrades
}
