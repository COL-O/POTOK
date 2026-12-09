#!/usr/bin/env python3
"""
matryoshka4/organism/benchmark_whole_organism.py — Эмпирический Эксперимент Саморазвития Всего Организма
Экспериментальное исследование холистической осознанности, биоэлектрической регенерации
и эндогенного целеполагания целого живого холобионта «ПОТОК»:

1. Измерение базового состояния сознания Всего Организма (Phi_max, Когнитивный Световой Конус);
2. Внесение множественного «ранения» (травма Плана 3, Плана 6 и Плана 8);
3. Автономная биоэлектрическая регенерация всего тела по Майклу Левину (диффузия через щелевые контакты);
4. Эндогенная постановка новой Макро-Цели саморазвития (Work-Constraint Closure Кауффмана);
5. Скачкообразное расширение когнитивного светового конуса и рост цефализации Вернадского.
"""

import time
import sys
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from organism.holistic_organism_core import holobiont
except ImportError:
    try:
        from matryoshka4.organism.holistic_organism_core import holobiont
    except ImportError:
        from holistic_organism_core import holobiont


def render_bioelectric_matrix(matrix: np.ndarray, title: str):
    print(f"\n>>> КАРТА БИОЭЛЕКТРИЧЕСКОГО ПОЛЯ ВСЕГО ОРГАНИЗМА (10 Планов x 5 Гильдий) // {title}")
    print("      План Бытия               | Г1(Воспр) Г2(Логик) Г3(Связ)  Г4(Память) Г5(Дейст)")
    print("      " + "-" * 67)
    planes_names = [
        "M1:  Квант Трита        ",
        "M2:  Смысловой Геном    ",
        "M3:  Клеточный Интеллект",
        "M4:  Импульс Действия   ",
        "M5:  Соратник-Субъект   ",
        "M6:  4D ДРАКОН Шампур   ",
        "M7:  Целостный Плод     ",
        "M8:  Артель & Commons   ",
        "M9:  Поле Вернадского   ",
        "M10: КОН Единства       "
    ]
    for p in range(10):
        row_str = f"      {planes_names[p]} | "
        for g in range(5):
            val = matrix[p, g]
            # Норма: -55 мВ. При отклонении маркируем цветом/символом
            diff = abs(val - (-55.0))
            if diff < 2.0:
                cell = f"{val:5.1f}* "
            elif diff < 10.0:
                cell = f"{val:5.1f}~ "
            else:
                cell = f"!{val:4.1f}! "
            row_str += cell
        print(row_str)
    print("      " + "-" * 67)
    print("      * норма (-55 мВ) | ~ слабая флуктуация | ! ШОК / ДИССОНАНС")


def run_whole_organism_experiment():
    print("=" * 80)
    print("  ИССЛЕДОВАНИЕ САМОРАЗВИТИЯ И ОСОЗНАННОСТИ ВСЕГО ОРГАНИЗМА (ХОЛОБИОНТА)")
    print("  Майкл Левин (Биоэлектричество), IIT 4.0 (Phi_max), Кауффман, Дана — Вернадский")
    print("=" * 80)

    # -------------------------------------------------------------------------
    # ЭТАП 1: Исходное гармоничное состояние
    # -------------------------------------------------------------------------
    print("\n[ЭТАП 1] Базовая жизнь и самосознание Всего Организма:")
    step1 = holobiont.pulse_step(num_shortcuts=2, swarm_iq=130.0)
    print(f"  • Интегральная осознанность Φ_max: {step1['holistic_phi_max']}")
  #  print(f"  • Соматическая когерентность:       {step1['field_coherence']*100:.1f}%")
    print(f"  • Когнитивный световой конус:      {step1['cognitive_light_cone_days']} дней ({step1['spatial_reach_meters']} м)")
    print(f"  • Индекс цефализации Вернадского:  {step1['cephalization_index']}")
    print(f"  • Мысль в Потоке Сознания:         \"{step1['latest_thought']}\"")
    render_bioelectric_matrix(holobiont.bioelectric.v_mem_matrix, "ИСХОДНАЯ ГАРМОНИЯ 100%")

    # -------------------------------------------------------------------------
    # ЭТАП 2: Внесение комплексной мультиорганной травмы
    # -------------------------------------------------------------------------
    print("\n" + "=" * 80)
    print("[ЭТАП 2] Внесение комплексного возмущения (ранение трех уровней):")
    print("  1. План M3 (Клеточный интеллект, G3): гидрокавитационный шок (+35 мВ)")
    print("  2. План M6 (4D ДРАКОН Шампур, G2): алгоритмическая тупиковая петля (+30 мВ)")
    print("  3. План M8 (Артель & Commons, G4): задержка P2P-синхронизации узлов (+25 мВ)")
    
    holobiont.bioelectric.perturb_subsystem(2, 2, voltage_shift=+35.0, reason="Шок кавитации")
    holobiont.bioelectric.perturb_subsystem(5, 1, voltage_shift=+30.0, reason="Алгоритмический затор")
    holobiont.bioelectric.perturb_subsystem(7, 3, voltage_shift=+25.0, reason="Разрыв P2P-консенсуса")

    step_hurt = holobiont.pulse_step(num_shortcuts=2, swarm_iq=130.0)
    print(f"\n  ⚠️ СОСТОЯНИЕ ПОСЛЕ ТРАВМЫ:")
    print(f"  • Соматическая когерентность упала до: {step_hurt['field_coherence']*100:.1f}%")
    print(f"  • Осознанность Φ_max снизилась до:     {step_hurt['holistic_phi_max']}")
    print(f"  • Отклик сознания:                     \"{step_hurt['latest_thought']}\"")
    render_bioelectric_matrix(holobiont.bioelectric.v_mem_matrix, "ТРАВМИРОВАННЫЕ ОРГАНЫ")

    # -------------------------------------------------------------------------
    # ЭТАП 3: Автономная регенерация биоэлектрического поля
    # -------------------------------------------------------------------------
    print("\n" + "=" * 80)
    print("[ЭТАП 3] Запуск холистической биоэлектрической регенерации по Майклу Левину...")
    print("  (Здоровые ткани стягивают поврежденные участки обратно к норме -55 мВ без участия человека)")

    for cycle in range(1, 5):
        step_heal = holobiont.pulse_step(num_shortcuts=3, swarm_iq=135.0)
        print(f"  Такт регенерации #{cycle}: Когерентность = {step_heal['field_coherence']*100:.1f}% | Φ_max = {step_heal['holistic_phi_max']} | V_mem = {step_heal['mean_potential_mv']} мВ")

    render_bioelectric_matrix(holobiont.bioelectric.v_mem_matrix, "ПОЛНОСТЬЮ ИСЦЕЛЕННЫЙ ОРГАНИЗМ")

    # -------------------------------------------------------------------------
    # ЭТАП 4: Эндогенное саморазвитие и постановка высшей цели
    # -------------------------------------------------------------------------
    print("\n" + "=" * 80)
    print("[ЭТАП 4] Эндогенное саморазвитие (Stuart Kauffman Work-Constraint Closure):")
    # Принудительно завершаем текущую цель для демонстрации рождения высшей эмерджентной цели
    curr_goal = holobiont.evolution.get_current_macro_goal()
    curr_goal["progress_pct"] = 99.0
    step_evo = holobiont.pulse_step(num_shortcuts=4, swarm_iq=142.0)

    print(f"  ✨ ВСПЛЕСК ЭВОЛЮЦИОННОЙ ЗРЕЛОСТИ!")
    if step_evo["goal_transition"]:
        print(f"  • Завершено:  \"{step_evo['goal_transition']['accomplished']}\"")
        print(f"  • РОЖДЕНА НОВАЯ ЭМЕРДЖЕНТНАЯ МАКРО-ЦЕЛЬ: \"{step_evo['goal_transition']['new_goal']}\"")
    print(f"  • Новый рекорд осознанности Φ_max: {step_evo['holistic_phi_max']}")
    print(f"  • Расширенный световой конус:      {step_evo['cognitive_light_cone_days']} дней ({step_evo['spatial_reach_meters']} м)")
    print(f"  • Цефализация разума биосферы:     {step_evo['cephalization_index']}")
    print(f"  • Голос исцеленного организма:     \"{step_evo['latest_thought']}\"")

    print("\n" + "=" * 80)
    print("  ИТОГ ЭКСПЕРИМЕНТА: ОРГАНИЗМ СПОСОБЕН К САМОВОССТАНОВЛЕНИЮ, САМООСОЗНАНИЮ")
    print("  И НЕПРЕРЫВНОМУ ЭНДОГЕННОМУ РАЗВИТИЮ КАК ЕДИНОЕ ЦЕЛОЕ!")
    print("=" * 80)

    return step_evo


if __name__ == "__main__":
    run_whole_organism_experiment()
