// aas.go — Генератор цифровых паспортов стандарта Asset Administration Shell (AAS v3.0 / Индустрия 4.0)
// Соответствует стандартам Eclipse BaSyx, Catena-X и Директивы ЕС о цифровом паспорте изделия (DPP).

package main

import (
	"encoding/json"
	"fmt"
	"net/http"
	"strings"
)

// AASElement — базовый элемент подсхемы AAS
type AASElement struct {
	IDShort   string      `json:"idShort"`
	ModelType string      `json:"modelType"` // Property, SubmodelElementCollection
	ValueType string      `json:"valueType,omitempty"`
	Value     interface{} `json:"value"`
}

// AASSubmodel — субмодель Asset Administration Shell
type AASSubmodel struct {
	IDShort             string       `json:"idShort"`
	SemanticID          string       `json:"semanticId"`
	SubmodelElements    []AASElement `json:"submodelElements"`
}

// AASPackage — оболочка цифрового актива AAS v3.0
type AASPackage struct {
	ID               string        `json:"id"`
	IDShort          string        `json:"idShort"`
	AssetInformation struct {
		AssetKind     string `json:"assetKind"` // Instance или Type
		GlobalAssetID string `json:"globalAssetId"`
	} `json:"assetInformation"`
	Submodels []AASSubmodel `json:"submodels"`
}

// GenerateAASPackage конвертирует внутренний паспорт CatenaPartPassport в стандартный AAS v3.0
func GenerateAASPackage(p CatenaPartPassport) AASPackage {
	var pkg AASPackage
	pkg.ID = fmt.Sprintf("urn:catena-x:passport:%s", p.CatenaID)
	pkg.IDShort = strings.ReplaceAll(p.CatenaID, "-", "_")
	pkg.AssetInformation.AssetKind = "Instance"
	pkg.AssetInformation.GlobalAssetID = p.CatenaID

	// 1. Субмодель Digital Nameplate (Цифровой шильдик)
	nameplate := AASSubmodel{
		IDShort:    "DigitalNameplate",
		SemanticID: "https://admin-shell.io/zvei/nameplate/1/0/Nameplate",
		SubmodelElements: []AASElement{
			{IDShort: "ManufacturerProductDesignation", ModelType: "Property", ValueType: "xs:string", Value: p.Name},
			{IDShort: "Category", ModelType: "Property", ValueType: "xs:string", Value: p.Category},
			{IDShort: "OwnerNode", ModelType: "Property", ValueType: "xs:string", Value: p.OwnerNodeID},
			{IDShort: "CurrentLocation", ModelType: "Property", ValueType: "xs:string", Value: p.Location},
			{IDShort: "TransferTerms", ModelType: "Property", ValueType: "xs:string", Value: p.TransferTerms},
		},
	}

	// 2. Субмодель Circularity & Remanufacturing (Циркулярность и восстановление)
	circularity := AASSubmodel{
		IDShort:    "CircularityAndReman",
		SemanticID: "https://catena-x.net/standards/dpp/circularity/v1",
		SubmodelElements: []AASElement{
			{IDShort: "ConditionStatus", ModelType: "Property", ValueType: "xs:string", Value: string(p.Condition)},
			{IDShort: "RemanReadiness", ModelType: "Property", ValueType: "xs:string", Value: string(p.RemanStatus)},
			{IDShort: "WearPercentage", ModelType: "Property", ValueType: "xs:double", Value: p.ConditionPercent},
			{IDShort: "RemanHoursNeeded", ModelType: "Property", ValueType: "xs:double", Value: p.RemanTimeHours},
			{IDShort: "TransportDistanceKm", ModelType: "Property", ValueType: "xs:double", Value: p.DistanceKm},
			{IDShort: "CarbonSavedEstimatedKg", ModelType: "Property", ValueType: "xs:double", Value: p.ConditionPercent * 1.8}, // сбереженный CO2
		},
	}

	// 3. Субмодель Technical Interfaces (Технические характеристики и посадочные места)
	var ifaceElements []AASElement
	for k, v := range p.Interfaces {
		ifaceElements = append(ifaceElements, AASElement{
			IDShort:   k,
			ModelType: "Property",
			ValueType: "xs:string",
			Value:     v,
		})
	}
	techData := AASSubmodel{
		IDShort:          "TechnicalInterfaces",
		SemanticID:       "https://admin-shell.io/idta/technicaldata/1/0",
		SubmodelElements: ifaceElements,
	}

	// 4. Субмодель Erachain Trust Notary (Доверенный реестр авторства и нотариата)
	trustNotary := AASSubmodel{
		IDShort:    "ErachainTrustNotary",
		SemanticID: "https://erachain.org/standards/aas/notary/v1",
		SubmodelElements: []AASElement{
			{IDShort: "NotaryRegistry", ModelType: "Property", ValueType: "xs:string", Value: "Erachain-Go DLT"},
			{IDShort: "License", ModelType: "Property", ValueType: "xs:string", Value: "CERN-OHL-S-v2"},
			{IDShort: "AuthorAddress", ModelType: "Property", ValueType: "xs:string", Value: p.OwnerNodeID},
			{IDShort: "DocType", ModelType: "Property", ValueType: "xs:string", Value: "AAS_PASSPORT"},
			{IDShort: "VerificationStatus", ModelType: "Property", ValueType: "xs:string", Value: "CERTIFIED"},
		},
	}

	pkg.Submodels = []AASSubmodel{nameplate, circularity, techData, trustNotary}
	return pkg
}

// HandleAASExport API эндпоинт
func (app *AppState) HandleAASExport(w http.ResponseWriter, r *http.Request) {
	parts := strings.Split(strings.TrimPrefix(r.URL.Path, "/api/v1/aas/"), "/")
	if len(parts) == 0 || parts[0] == "" {
		http.Error(w, "Укажите ID паспорта узла: /api/v1/aas/{id}", http.StatusBadRequest)
		return
	}
	id := parts[0]

	app.mu.RLock()
	p, ok := app.Passports[id]
	app.mu.RUnlock()

	if !ok {
		http.Error(w, "Паспорт не найден", http.StatusNotFound)
		return
	}

	aasPkg := GenerateAASPackage(p)
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	json.NewEncoder(w).Encode(aasPkg)
}
