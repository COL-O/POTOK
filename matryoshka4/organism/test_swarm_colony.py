#!/usr/bin/env python3
"""
matryoshka4/organism/test_swarm_colony.py — Модульные тесты суперорганизма пчелиного роя
Проверка:
  1. Танцпол разведчиц (Waggle Dance), кросс-ингибирование и кворумный консенсус (Thomas Seeley);
  2. Стигмергические соты (хранение нектара знаний, перги опыта, расплода артелей);
  3. Контур самоулучшения П.К. Анохина (акцептор действия, обратная афферентация, рост IQ);
  4. Терморегуляция роевого гомеостаза;
  5. Роение и отпочкование дочерних артелей.
"""

import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

try:
    from organism.swarm_colony import (
        SuperorganismSwarmColony,
        WaggleDanceFloor,
        HoneybeeScout,
        StigmergicComb,
        AnokhinFunctionalSystem
    )
except ImportError:
    from matryoshka4.organism.swarm_colony import (
        SuperorganismSwarmColony,
        WaggleDanceFloor,
        HoneybeeScout,
        StigmergicComb,
        AnokhinFunctionalSystem
    )


class TestSwarmColony(unittest.TestCase):
    def setUp(self):
        self.colony = SuperorganismSwarmColony(colony_name="ТЕСТ-АРТЕЛЬ-АПИС")

    def test_waggle_dance_and_quorum_consensus(self):
        floor = WaggleDanceFloor(quorum_threshold=10)
        floor.register_proposal("s1", "Качественное решение", 0.92, 45.0)
        floor.register_proposal("s2", "Посредственное решение", 0.30, 180.0)

        # Прогон до кворума
        reached = False
        for _ in range(10):
            res = floor.step_dance_cycle()
            if res["consensus_reached"]:
                reached = True
                break

        self.assertTrue(reached, "Рой должен достичь кворума через танцы и взаимное торможение")
        self.assertEqual(floor.chosen_hypothesis, "Качественное решение",
                         "Победить должно решение с наивысшим качеством нектара")

    def test_stigmergic_comb(self):
        comb = StigmergicComb()
        self.assertGreaterEqual(len(comb.cells), 6)

        c = comb.store_knowledge("NECTAR", "Троичный алгоритм Катунь-70", 1.0)
        self.assertIn(c.cell_id, comb.cells)
        self.assertEqual(c.kind, "NECTAR")

        # Проверка феромонов
        c.decay_pheromone(0.2)
        self.assertLess(c.pheromone_intensity, 1.0)
        c.refresh_pheromone(0.4)
        self.assertGreaterEqual(c.pheromone_intensity, 0.9)

        top = comb.get_highest_pheromone_cells(3)
        self.assertEqual(len(top), 3)

    def test_anokhin_learning_loop(self):
        anokhin = AnokhinFunctionalSystem()
        init_comp = anokhin.cumulative_competency

        # Прогон совпадения
        res_match = anokhin.execute_learning_cycle("Гидротест", 180.0, 180.02)
        self.assertTrue(res_match["matches_acceptor"])
        self.assertIn("ПОЛНОЕ СОВПАДЕНИЕ", res_match["verdict"])
        self.assertGreater(res_match["updated_competency"], init_comp)

        # Прогон рассогласования
        res_mismatch = anokhin.execute_learning_cycle("Сварка", 10.0, 8.5)
        self.assertFalse(res_mismatch["matches_acceptor"])
        self.assertIn("РАССОГЛАСОВАНИЕ", res_mismatch["verdict"])
        self.assertGreater(res_mismatch["updated_competency"], res_match["updated_competency"])

    def test_thermoregulation_homeostasis(self):
        # Мороз -25°C
        t_cold = self.colony.regulate_homeostasis(-25.0)
        self.assertGreaterEqual(t_cold, 33.5)
        self.assertLessEqual(t_cold, 36.5)

        # Жара +45°C
        t_hot = self.colony.regulate_homeostasis(45.0)
        self.assertGreaterEqual(t_hot, 34.5)
        self.assertLessEqual(t_hot, 36.5)

    def test_swarming_reproduction(self):
        # Добавляем ячейки, чтобы превысить порог роения
        for i in range(5):
            self.colony.comb.store_knowledge("BEEBREAD", f"Опыт операции {i}")

        ev = self.colony.check_and_trigger_swarming()
        self.assertIsNotNone(ev)
        self.assertTrue(ev["swarming_event"])
        self.assertEqual(self.colony.swarms_reproduced_count, 1)

    def test_swarm_iq_growth(self):
        status_init = self.colony.get_status_overview()
        iq_init = status_init["swarm_iq"]

        # Выполняем обучение и добавляем знания
        self.colony.anokhin.execute_learning_cycle("Оптимизация фланца", 1.0, 1.0)
        self.colony.comb.store_knowledge("NECTAR", "Новый метод ремануфактуринга")

        status_after = self.colony.get_status_overview()
        self.assertGreater(status_after["swarm_iq"], iq_init,
                           "Коллективный Swarm IQ должен непрерывно расти при накоплении опыта")


if __name__ == "__main__":
    unittest.main()
