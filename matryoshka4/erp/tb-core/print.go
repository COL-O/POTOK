package main

import (
	"fmt"
	"net/http"
	"strings"
)

// HandlePrintQR отдает HTML страницу с биркой 100x60 мм для термопринтера
func (app *AppState) HandlePrintQR(w http.ResponseWriter, r *http.Request) {
	id := strings.TrimPrefix(r.URL.Path, "/api/v1/print/qr/")
	if id == "" {
		http.Error(w, "Missing passport ID", http.StatusBadRequest)
		return
	}

	app.mu.RLock()
	p, exists := app.Passports[id]
	app.mu.RUnlock()

	if !exists {
		http.Error(w, "Passport not found", http.StatusNotFound)
		return
	}

	w.Header().Set("Content-Type", "text/html; charset=utf-8")
	html := fmt.Sprintf(`<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>QR Бирка %s</title>
<style>
  @page { size: 100mm 60mm; margin: 0; }
  body { width: 100mm; height: 60mm; margin: 0; padding: 4mm; box-sizing: border-box; font-family: monospace; }
  .label-box { border: 2px solid #000; padding: 4mm; height: 100%%; display: flex; flex-direction: column; justify-content: space-between; }
  .header { font-size: 14pt; font-weight: bold; border-bottom: 1px solid #000; padding-bottom: 2mm; display: flex; justify-content: space-between; }
  .row { font-size: 10pt; margin-top: 1.5mm; }
  .qr-mock { font-size: 8pt; border: 1px dashed #000; padding: 2mm; text-align: center; margin-top: 2mm; }
  .badge { background: #000; color: #fff; padding: 1mm 2mm; border-radius: 2px; }
</style>
</head>
<body onload="window.print()">
<div class="label-box">
  <div class="header">
    <span>%s</span>
    <span class="badge">%s</span>
  </div>
  <div class="row"><b>УЗЕЛ:</b> %s</div>
  <div class="row"><b>КАТЕГОРИЯ:</b> %s | <b>СОСТОЯНИЕ:</b> %s (%.0f%%)</div>
  <div class="row"><b>СТАТУС REMAN:</b> %s | <b>ВОССТ.:</b> %.1f ч</div>
  <div class="row"><b>ЛОКАЦИЯ:</b> %s (плечо %.1f км)</div>
  <div class="row"><b>УСЛОВИЯ:</b> %s</div>
  <div class="qr-mock">[QR: matryoshka://catena/passport/%s]</div>
</div>
</body>
</html>`, p.CatenaID, p.CatenaID, p.Condition, p.Name, p.Category, p.Condition, p.ConditionPercent, p.RemanStatus, p.RemanTimeHours, p.Location, p.DistanceKm, p.TransferTerms, p.ID)

	w.Write([]byte(html))
}

// HandlePrintWaybill отдает путевой лист манипулятора / сборочный наряд A4
func (app *AppState) HandlePrintWaybill(w http.ResponseWriter, r *http.Request) {
	id := strings.TrimPrefix(r.URL.Path, "/api/v1/print/waybill/")
	if id == "" {
		http.Error(w, "Missing plan ID", http.StatusBadRequest)
		return
	}

	app.mu.RLock()
	plan, exists := app.Plans[id]
	app.mu.RUnlock()

	if !exists {
		http.Error(w, "Assembly plan not found", http.StatusNotFound)
		return
	}

	var rows strings.Builder
	for slotID, cand := range plan.Slots {
		rows.WriteString(fmt.Sprintf(`<tr>
      <td>%s</td>
      <td>%s (%s)</td>
      <td>%s</td>
      <td>%s</td>
      <td>%.1f км</td>
      <td>%.1f ч</td>
      <td>%s</td>
    </tr>`, slotID, cand.Passport.Name, cand.Passport.CatenaID, cand.Passport.Location, cand.Passport.TransferTerms, cand.Passport.DistanceKm, cand.Passport.RemanTimeHours, cand.Compatibility.Type))
	}

	w.Header().Set("Content-Type", "text/html; charset=utf-8")
	html := fmt.Sprintf(`<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>Путевой лист сборки %s</title>
<style>
  @page { size: A4 portrait; margin: 15mm; }
  body { font-family: sans-serif; font-size: 11pt; line-height: 1.4; }
  h1 { font-size: 18pt; border-bottom: 2px solid #333; padding-bottom: 4mm; }
  table { width: 100%%; border-collapse: collapse; margin-top: 5mm; }
  th, td { border: 1px solid #999; padding: 2.5mm; text-align: left; }
  th { background: #eee; }
  .summary { margin-top: 6mm; padding: 4mm; background: #f9f9f9; border-left: 4px solid #333; }
</style>
</head>
<body onload="window.print()">
  <h1>МАТРЁШКА-4.0 // ПУТЕВОЙ ЛИСТ СБОРКИ</h1>
  <p><b>ПЛАН:</b> %s | <b>МОДЕЛЬ:</b> %s | <b>ДАТА:</b> %s</p>
  
  <table>
    <thead>
      <tr>
        <th>Слот</th>
        <th>Узел (Catena-ID)</th>
        <th>Место забора</th>
        <th>Условия</th>
        <th>Плечо</th>
        <th>Reman</th>
        <th>Стыковка</th>
      </tr>
    </thead>
    <tbody>
      %s
    </tbody>
  </table>

  <div class="summary">
    <p><b>ИТОГО ОЦЕНКА OFacT:</b> %.2f</p>
    <p><b>ОБЩАЯ ТРУДОЕМКОСТЬ ВОССТАНОВЛЕНИЯ:</b> %.1f часов</p>
    <p><b>ДЕФИЦИТНЫЕ СЛОТЫ:</b> %v</p>
    <p><b>ПОДПИСЬ МАСТЕРА ЦЕХА:</b> ___________________</p>
  </div>
</body>
</html>`, plan.PlanID, plan.PlanID, plan.TargetModel, plan.CreatedAt.Format("2006-01-02 15:04"), rows.String(), plan.TotalScore, plan.TotalRemanH, plan.DeficitSlots)

	w.Write([]byte(html))
}
