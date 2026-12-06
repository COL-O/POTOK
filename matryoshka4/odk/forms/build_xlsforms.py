#!/usr/bin/env python3
"""Генератор реальных ODK XLSForm (.xlsx) для полевого сбора Матрёшки-4.0."""

import openpyxl

def build_intake():
    wb = openpyxl.Workbook()
    # Sheet 1: survey
    ws = wb.active
    ws.title = "survey"
    ws.append(["type", "name", "label", "hint", "required"])
    ws.append(["text", "part_name", "Название узла / агрегата", "Например: Дизель 2V78F или Гидронасос НШ-32", "yes"])
    ws.append(["select_one categories", "category", "Категория компонента", "Выберите основную категорию узла", "yes"])
    ws.append(["select_one conditions", "condition", "Фактическое состояние", "NEW, REMAN, USED или SCRAP", "yes"])
    ws.append(["integer", "condition_percent", "Оценка состояния (%)", "От 0 до 100", "yes"])
    ws.append(["decimal", "reman_hours", "Оценка часов на восстановление (ч)", "0 если готов к сборке", "no"])
    ws.append(["select_one transfer_terms", "transfer_terms", "Условия передачи узла", "Дар, бартер, выкуп, пай", "yes"])
    ws.append(["text", "location", "Местонахождение (двор/гараж/цех)", "Укажите ориентир или адрес", "yes"])
    ws.append(["geopoint", "gps", "GPS координаты точки забора", "Зафиксируйте координаты для манипулятора", "no"])
    ws.append(["image", "photo", "Фотография узла / шильдика", "Сделайте чёткий снимок шильдика и креплений", "no"])
    ws.append(["text", "interfaces_notes", "Характеристики стыковки", "Фланец, шлицы, посадочный диаметр, давление", "no"])

    # Sheet 2: choices
    wc = wb.create_sheet("choices")
    wc.append(["list_name", "name", "label"])
    # categories
    wc.append(["categories", "engine", "Двигатель (ДВС / электро)"])
    wc.append(["categories", "hydraulics", "Гидравлика (насос, распределитель, гидромотор)"])
    wc.append(["categories", "chassis", "Шасси / рама"])
    wc.append(["categories", "axle", "Мост / редуктор"])
    wc.append(["categories", "hitch", "Навеска / сцепное устройство"])
    wc.append(["categories", "electrical", "Электрика / датчики / пульт"])
    # conditions
    wc.append(["conditions", "NEW", "Новый (с хранения)"])
    wc.append(["conditions", "REMAN", "Восстановленный (Reman)"])
    wc.append(["conditions", "USED", "Б/У рабочий"])
    wc.append(["conditions", "SCRAP", "На запчасти / лом"])
    # transfer terms
    wc.append(["transfer_terms", "дар", "Дар (в общий фонд кооператива, +карма)"])
    wc.append(["transfer_terms", "бартер", "Бартер (в обмен на другие узлы / трудочасы)"])
    wc.append(["transfer_terms", "выкуп", "Выкуп (через LETS / взаимозачет)"])
    wc.append(["transfer_terms", "пай", "Внесение в качестве пая в технику"])

    # Sheet 3: settings
    ws_set = wb.create_sheet("settings")
    ws_set.append(["form_title", "form_id", "version"])
    ws_set.append(["Приём узлов и компонентов (Catena-X)", "tb_intake_v1", "2026120601"])

    wb.save("matryoshka4/odk/forms/intake.xlsx")
    print("Создана форма: matryoshka4/odk/forms/intake.xlsx")

def build_handover():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "survey"
    ws.append(["type", "name", "label", "hint", "required"])
    ws.append(["text", "plan_id", "Номер сборочного плана / наряда", "Например: plan-12345", "yes"])
    ws.append(["text", "machine_model", "Модель собранной техники", "Например: GVCS-LIFETRAC-V1", "yes"])
    ws.append(["text", "master_name", "ФИО мастера сборки", "Кто проводил финальные испытания", "yes"])
    ws.append(["text", "recipient_name", "ФИО получателя / оператора", "Кому передаётся техника в работу", "yes"])
    ws.append(["decimal", "operating_hours", "Начальные моточасы техники", "Показания счётчика", "yes"])
    ws.append(["select_one handover_status", "status", "Статус приёмки", "Готов к работе / Есть замечания", "yes"])
    ws.append(["image", "tractor_photo", "Фотография собранного трактора", "Общий план в цеху", "no"])
    ws.append(["text", "notes", "Замечания и рекомендации по ТО", "Что учесть при первом ТО (50 моточасов)", "no"])

    wc = wb.create_sheet("choices")
    wc.append(["list_name", "name", "label"])
    wc.append(["handover_status", "ACCEPTED", "Принято без замечаний, допущен к работе"])
    wc.append(["handover_status", "NEEDS_TUNING", "Требуется донастройка гидравлики"])
    wc.append(["handover_status", "REJECTED", "Не принят (отправлен на доработку)"])

    ws_set = wb.create_sheet("settings")
    ws_set.append(["form_title", "form_id", "version"])
    ws_set.append(["Акт приёма-сдачи техники GVCS", "tb_handover_v1", "2026120601"])

    wb.save("matryoshka4/odk/forms/handover.xlsx")
    print("Создана форма: matryoshka4/odk/forms/handover.xlsx")

if __name__ == "__main__":
    build_intake()
    build_handover()
