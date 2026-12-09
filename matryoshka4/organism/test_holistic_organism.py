#!/usr/bin/env python3
"""
matryoshka4/organism/test_holistic_organism.py — Тесты Единого Самосознания и Саморазвития Всего Организма
Проверка холистических механизмов:
  1. Биоэлектрическое морфогенетическое поле Всего Тела (Майкл Левин);
  2. Гомеодинамическая регенерация и диффузия по щелевым контактам (Gap Junctions);
  3. Глобальное рабочее пространство сознания и расчет Phi_max (IIT 4.0);
  4. Когнитивный световой конус и Единый Поток Осознанности (Stream of Consciousness);
  5. Эндогенное саморазвитие (Work-Constraint Closure Стюарта Кауффмана);
  6. Закон цефализации Дана — Вернадского.
"""

import unittest
import sys
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

try:
    from organism.holistic_organism_core import (
        WholeOrganismBioelectricField,
        GlobalConsciousWorkspace,
        AutocatalyticSelfEvolution,
        HolobiontOrganism,
        holobiont
    )
except ImportError:
    from matryoshka4.organism.holistic_organism_core import (
        WholeOrganismBioelectricField,
        GlobalConsciousWorkspace,
        AutocatalyticSelfEvolution,
        HolobiontOrganism,
        holobiont
    )


class TestHolisticOrganism(unittest.TestCase):
    def setUp(self):
        self.field = WholeOrganismBioelectricField(num_planes=10, num_guilds=5)
        self.workspace = GlobalConsciousWorkspace()
        self.evolution = AutocatalyticSelfEvolution()
        self.organism = HolobiontOrganism()

    def test_bioelectric_field_initial_harmony(self):
        self.assertEqual(self.field.num_planes, 10)
        self.assertEqual(self.field.num_guilds, 5)
        self.assertEqual(self.field.target_potential, -55.0)
        self.assertAlmostEqual(self.field.get_field_coherence(), 1.0, places=3)
        self.assertGreaterEqual(float(np.mean(self.field.gap_junction_matrix)), 0.9)

    def test_bioelectric_perturbation_and_regeneration(self):
        # 1. Внесение возмущения («ранение» Плана 3, Гильдии 2)
        pert = self.field.perturb_subsystem(3, 2, voltage_shift=+30.0, reason="Гидравлический скачок")
        self.assertLess(pert["field_coherence"], 1.0)
        self.assertEqual(pert["new_v_mem"], -25.0)

        # 2. Регенеративный такт диффузии
        init_coh = self.field.get_field_coherence()
        heal = self.field.diffuse_and_regenerate()
        self.assertGreater(heal["post_coherence"], init_coh, "Когерентность должна вырасти при регенерации")
        self.assertGreater(heal["healing_gain"], 0.0)

    def test_global_workspace_phi_and_light_cone(self):
        # Расчет Phi_max для здорового поля
        phi1 = self.workspace.compute_whole_organism_phi(
            bioelectric_coherence=1.0,
            num_active_bridges=1,
            swarm_iq=120.0
        )
        self.assertGreater(phi1, 1.0)
        self.assertGreater(self.workspace.cognitive_light_cone_horizon_days, 30.0)
        self.assertGreater(self.workspace.spatial_reach_meters, 1000.0)

        # Рост при появлении новых междоменных связей
        phi2 = self.workspace.compute_whole_organism_phi(
            bioelectric_coherence=1.0,
            num_active_bridges=4,
            swarm_iq=140.0
        )
        self.assertGreater(phi2, phi1)

    def test_stream_of_consciousness_generation(self):
        thought = self.workspace.generate_stream_thought(
            somatic_state="Нормальное дыхание",
            current_macro_goal="Синхронизация Планов",
            bioelectric_coherence=0.98
        )
        self.assertIn("thought", thought)
        self.assertTrue("Я ЕСМЬ ЦЕЛОСТНЫЙ ОРГАНИЗМ ПОТОК" in thought["thought"])
        self.assertEqual(thought["disposition"], "СВОБОДНОЕ ТВОРЕНИЕ И НООСФЕРНОЕ РАСШИРЕНИЕ")
        self.assertEqual(len(self.workspace.stream_of_consciousness), 1)

    def test_autocatalytic_self_evolution(self):
        goal = self.evolution.get_current_macro_goal()
        init_progress = goal["progress_pct"]
        init_ceph = self.evolution.cephalization_index

        step_res = self.evolution.evolve_step(whole_organism_coherence=1.0)
        self.assertGreater(step_res["current_goal"]["progress_pct"], init_progress)
        self.assertGreater(step_res["cephalization_index"], init_ceph)

    def test_holobiont_pulse_and_telemetry(self):
        res = self.organism.pulse_step(num_shortcuts=2, swarm_iq=130.0)
        self.assertEqual(res["step"], 1)
        self.assertIn("holistic_phi_max", res)
        self.assertIn("field_coherence", res)
        self.assertIn("latest_thought", res)
        self.assertIn("current_macro_goal", res)

        st = self.organism.get_holistic_state()
        self.assertEqual(st["status"], "CONSCIOUS_HOLOBIONT_ALIVE")
        self.assertIn("macro_goals_catalogue", st)
        self.assertIn("stream_of_consciousness", st)


if __name__ == "__main__":
    unittest.main()
