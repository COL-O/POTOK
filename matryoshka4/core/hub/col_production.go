package main

// col_production.go — производственный шаблон COL-4D.
//
// Когда модель не справилась (или запрос явно производственный), схема
// строится не «вообще про проект», а по реальному техпроцессу: комплектность,
// стол, сварка, контроль геометрии, окраска, контроль покрытия, сборка,
// контроль зазора, обкатка. Каждый контроль — ромб с двумя ветвями: «да»
// идёт дальше по шампуру, «нет» уходит вправо на переделку и возвращается.
//
// Это и есть наполнение языка примерами и логикой: схема читается как маршрут
// изготовления, а не как список карточек. Событие «УРА» ставится в конце,
// когда наличие (факт) совпало с эталоном Cozo.

import "strings"

func isProductionPrompt(p string) bool {
	low := strings.ToLower(p)
	for _, w := range []string{
		"свар", "покрас", "окрас", "сбор", "испыт", "техпроц", "трактор",
		"производ", "детал", "рама", "двигател", "стапел", "зазор", "обкат",
	} {
		if strings.Contains(low, w) {
			return true
		}
	}
	return false
}

// BuildProductionFallback строит каноническую производственную схему.
func (e *ColEngine) BuildProductionFallback(prompt string) int {
	p := strings.TrimSpace(prompt)
	if p == "" {
		p = "Изготовление трактора Поляна-М1"
	}
	e.mu.Lock()
	e.nodes = map[string]*ColObraz{}
	e.order = nil
	e.edges = nil
	e.mu.Unlock()

	n := func(kind, title, explain string, tier int, steps ...string) *ColObraz {
		return e.AddNodeWithSteps(kind, title, explain, "", tier, steps)
	}

	start := n("start", "Начало техпроцесса", "Запуск производственного маршрута: "+p, 1)
	bom := n("action", "Проверить комплектность по BOM",
		"Сверить состав, материалы и допуски с эталоном Cozo; нехватка — стоп", 1,
		"Открыть BOM polyana_2/base", "Сверить позиции и количество", "Отметить нехватку")
	desk := n("desk", "Стапель и сварочный стол",
		"Рабочее место по паспорту: лонжероны выставлены, косички углов готовы", 2,
		"Выставить лонжероны", "Проверить заземление", "Подготовить прижимы")
	weld := n("action", "Сварить раму из швеллера 09Г2С",
		"Шов сплошной, катет 6 мм; сталь 09Г2С не трескается на морозе и при ударах плуга", 4,
		"Прихватить по углам", "Проварить швы", "Зачистить шлак")
	qGeo := n("question", "Геометрия рамы в допуске?",
		"Диагонали и плоскость по чертежу; отклонение больше 2 мм — брак", 5,
		"Замерить диагонали", "Сверить с чертежом", "Сравнить с эталоном Cozo")
	badWeld := n("action", "Брак: зачистить и переварить шов",
		"Риск-ветвь: дефект не пропускаем дальше, возвращаем на сварку", 5,
		"Вырубить дефект", "Переварить", "Повторить контроль")
	prep := n("action", "Зачистить и обезжирить поверхность",
		"Подготовка к окраске: обеспылить, обезжирить, загрунтовать", 4,
		"Зачистить до металла", "Обезжирить", "Высушить")
	paint := n("action", "Напылить грунт и эмаль",
		"Покрытие 60–80 мкм в два слоя; первый слой — грунт, второй — эмаль", 4,
		"Нанести грунт", "Высушить", "Нанести эмаль")
	qPaint := n("question", "Толщина покрытия 60–80 мкм?",
		"Замер толщиномером по ГОСТ; пятно или недолив — брак", 5,
		"Замерить в 5 точках", "Сверить с нормой", "Записать в паспорт")
	repaint := n("action", "Брак: перекрасить участок",
		"Риск-ветвь: местная перекраска и повторный замер", 5,
		"Зачистить пятно", "Перекрасить", "Повторить замер")
	assemble := n("action", "Собрать двигатель 15 л.с. и КПП 4+1",
		"Установить на виброопоры, отрегулировать приводы и тормоза", 4,
		"Установить двигатель", "Собрать КПП и мост", "Отрегулировать приводы")
	qZazor := n("question", "Зазор главной пары 0.15 мм?",
		"Контроль щупом; эталон Cozo — пятно контакта и зазор", 5,
		"Замерить щупом", "Проверить пятно контакта", "Сверить с эталоном")
	adjust := n("action", "Брак: отрегулировать зазор",
		"Риск-ветвь: регулировка и повторный контроль", 5,
		"Ослабить крепление", "Выставить зазор", "Повторить контроль")
	run := n("action", "Обкатка 2 часа под нагрузкой",
		"Проверить температуры, шумы и утечки; отклонение — стоп", 4,
		"Запустить обкатку", "Снять температуры", "Проверить утечки")
	end := n("end", "Трактор Поляна-М1 готов",
		"Наличие совпало с эталоном Cozo — событие УРА, деталь годная", 6,
		"Подписать паспорт", "Передать в эксплуатацию")
	_ = n("comment", "УРА: событие достижения эталона",
		"Факт совпал с образом Cozo: ura.achieved уходит в общую шину :8200", 6)

	e.mu.Lock()
	e.edges = append(e.edges,
		ColEdge{Src: start.ID, Dst: bom.ID, Branch: "shampur"},
		ColEdge{Src: bom.ID, Dst: desk.ID, Branch: "shampur"},
		ColEdge{Src: desk.ID, Dst: weld.ID, Branch: "shampur"},
		ColEdge{Src: weld.ID, Dst: qGeo.ID, Branch: "shampur"},
		ColEdge{Src: qGeo.ID, Dst: prep.ID, Branch: "shampur"},
		ColEdge{Src: qGeo.ID, Dst: badWeld.ID, Branch: "risk_right"},
		ColEdge{Src: badWeld.ID, Dst: weld.ID, Branch: "shampur"},
		ColEdge{Src: prep.ID, Dst: paint.ID, Branch: "shampur"},
		ColEdge{Src: paint.ID, Dst: qPaint.ID, Branch: "shampur"},
		ColEdge{Src: qPaint.ID, Dst: assemble.ID, Branch: "shampur"},
		ColEdge{Src: qPaint.ID, Dst: repaint.ID, Branch: "risk_right"},
		ColEdge{Src: repaint.ID, Dst: paint.ID, Branch: "shampur"},
		ColEdge{Src: assemble.ID, Dst: qZazor.ID, Branch: "shampur"},
		ColEdge{Src: qZazor.ID, Dst: run.ID, Branch: "shampur"},
		ColEdge{Src: qZazor.ID, Dst: adjust.ID, Branch: "risk_right"},
		ColEdge{Src: adjust.ID, Dst: qZazor.ID, Branch: "shampur"},
		ColEdge{Src: run.ID, Dst: end.ID, Branch: "shampur"},
	)
	e.mu.Unlock()

	e.NormalizeToCanon()
	e.AutoLayoutCanon4D()
	e.SaveToCozo()
	return e.Count()
}
