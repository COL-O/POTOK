// gvcs_recipes.go — Открытый реестр модульных рецептов техники Global Village Construction Set (GVCS)
// Включает концепцию PowerCube (быстросъёмный унифицированный силовой модуль OSE)

package main

import (
	"encoding/json"
	"net/http"
)

// GVCSRecipe — рецепт машины с функциональными слотами вместо жёстких артикулов
type GVCSRecipe struct {
	ModelID     string            `json:"model_id"`
	Name        string            `json:"name"`
	Category    string            `json:"category"` // трактор, строительство, обработка, энергетика
	Description string            `json:"description"`
	PowerSource string            `json:"power_source"` // PowerCube или встроенный ДВС
	Slots       []SlotRequirement `json:"slots"`
}

var GVCSRecipes = map[string]GVCSRecipe{
	"GVCS-POWERCUBE-V1": {
		ModelID:     "GVCS-POWERCUBE-V1",
		Name:        "Универсальный силовой модуль PowerCube V1",
		Category:    "энергетика",
		Description: "Быстросъёмный силовой модуль (ДВС + гидронасос + бак на виброопорах с Quick-Disconnect). Подходит для 8 машин GVCS одновременно.",
		PowerSource: "standalone",
		Slots: []SlotRequirement{
			{SlotID: "engine_slot", Category: "engine", MinPowerHP: 20.0, InterfaceFilter: map[string]string{"type": "diesel_or_gas"}},
			{SlotID: "hydraulic_pump_slot", Category: "hydraulics", MinPressureBar: 180.0, InterfaceFilter: map[string]string{"type": "gear_or_piston"}},
		},
	},
	"GVCS-LIFETRAC-V1": {
		ModelID:     "GVCS-LIFETRAC-V1",
		Name:        "Тяжёлый открытый трактор LifeTrac V1",
		Category:    "трактор",
		Description: "Фермерский тяговый трактор с гидрообъёмным приводом всех 4 колёс и фронтальным погрузчиком.",
		PowerSource: "GVCS-POWERCUBE-V1",
		Slots: []SlotRequirement{
			{SlotID: "powercube_slot", Category: "powercube", MinPowerHP: 25.0},
			{SlotID: "front_axle_slot", Category: "axle", InterfaceFilter: map[string]string{"type": "drive_axle"}},
			{SlotID: "rear_axle_slot", Category: "axle", InterfaceFilter: map[string]string{"type": "drive_axle"}},
			{SlotID: "hydraulic_valve_slot", Category: "hydraulics", InterfaceFilter: map[string]string{"sections": "3+"}},
		},
	},
	"GVCS-MICROTRAC-V1": {
		ModelID:     "GVCS-MICROTRAC-V1",
		Name:        "Мини-трактор MicroTrac V1 (теплично-огородный)",
		Category:    "трактор",
		Description: "Компактный маневренный мини-трактор нулевого радиуса разворота для теплиц и приусадебных хозяйств.",
		PowerSource: "GVCS-POWERCUBE-V1",
		Slots: []SlotRequirement{
			{SlotID: "engine_slot", Category: "engine", MinPowerHP: 14.0},
			{SlotID: "hydraulic_pump_slot", Category: "hydraulics", MinPressureBar: 140.0},
			{SlotID: "wheel_motors_slot", Category: "hydraulics", InterfaceFilter: map[string]string{"type": "orbital_motor"}},
		},
	},
	"GVCS-CEB-PRESS-V1": {
		ModelID:     "GVCS-CEB-PRESS-V1",
		Name:        "Пресс грунтоблоков CEB Press V1",
		Category:    "строительство",
		Description: "Автоматический гидравлический пресс для производства прессованного кирпича из местной земли (до 16 блоков/мин).",
		PowerSource: "GVCS-POWERCUBE-V1",
		Slots: []SlotRequirement{
			{SlotID: "main_cylinder_slot", Category: "hydraulics", InterfaceFilter: map[string]string{"bore_mm": "125+"}},
			{SlotID: "hopper_shaker_slot", Category: "hydraulics", InterfaceFilter: map[string]string{"type": "secondary_cylinder"}},
		},
	},
}

// HandleGVCSRecipes отдаёт каталог открытой техники GVCS
func (app *AppState) HandleGVCSRecipes(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Content-Type", "application/json")
	var list []GVCSRecipe
	for _, rec := range GVCSRecipes {
		list = append(list, rec)
	}
	json.NewEncoder(w).Encode(map[string]interface{}{
		"standard": "Global Village Construction Set // Open Source Ecology",
		"count":    len(list),
		"recipes":  list,
	})
}
