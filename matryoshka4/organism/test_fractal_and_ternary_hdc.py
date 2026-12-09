#!/usr/bin/env python3
"""
matryoshka4/organism/test_fractal_and_ternary_hdc.py — Тесты Фрактальных Поверхностей (W-M 3D)
и Троичных Гипервекторов Смыслов (Ternary HDC / VSA).

Проверяет:
1. 3D фрактальную модель Вейерштрасса-Мандельброта (Weierstrass-Mandelbrot, 2026);
2. Параметры 3D шероховатости ISO 25178 (Sa, Sq, Sz, Ssk, Sku);
3. Упруго-пластический контакт микронеровностей и герметичность при 180 бар;
4. Квантование качества поверхности в Троичную Трилемму Брусенцова {-1, 0, +1};
5. Троичные гипервекторы (T-HDC): связывание (binding), объединение (bundling), перестановка (permutation);
6. Ассоциативную память чертежей и регламентов;
7. REST API эндпоинты drakon4d_runtime.
"""

import sys
import unittest
import numpy as np
from pathlib import Path
from flask import Flask

ORGANISM_DIR = Path(__file__).resolve().parent
WORKSPACE_ROOT = ORGANISM_DIR.parent.parent
sys.path.insert(0, str(ORGANISM_DIR))

from fractal_surfaces import WeierstrassMandelbrotSurface
from ternary_engine import (
    TernaryHypervector, TernaryAssociativeMemory,
    TRIT_NEG, TRIT_NUL, TRIT_POS
)
from drakon4d_runtime import drakon4d_bp


class TestFractalAndTernaryHDC(unittest.TestCase):

    def setUp(self):
        self.wm = WeierstrassMandelbrotSurface(D=2.25, G=1.5e-5, gamma=1.3, seed=42)
        app = Flask(__name__)
        app.register_blueprint(drakon4d_bp)
        self.client = app.test_client()

    def test_01_wm_surface_generation_and_shape(self):
        """Проверка генерации 3D фрактальной сетки Вейерштрасса-Мандельброта"""
        grid_size = 32
        span = 300.0
        X, Y, Z = self.wm.generate_surface_grid(size_xy=grid_size, span_um=span)
        
        self.assertEqual(X.shape, (grid_size, grid_size))
        self.assertEqual(Y.shape, (grid_size, grid_size))
        self.assertEqual(Z.shape, (grid_size, grid_size))
        self.assertTrue(np.all(np.isfinite(Z)))

    def test_02_iso25178_roughness_parameters(self):
        """Проверка расчёта параметров шероховатости ISO 25178 (Sa, Sq, Sz)"""
        _, _, Z = self.wm.generate_surface_grid(size_xy=32, span_um=300.0)
        params = self.wm.calculate_iso_roughness(Z)
        
        self.assertIn("Sa_um", params)
        self.assertIn("Sq_um", params)
        self.assertIn("Sz_um", params)
        self.assertIn("Ssk", params)
        self.assertIn("Sku", params)
        
        self.assertGreater(params["Sa_um"], 0.0)
        self.assertGreaterEqual(params["Sq_um"], params["Sa_um"])
        self.assertGreater(params["Sz_um"], params["Sq_um"])

    def test_03_fractal_sealing_trilemma(self):
        """Проверка квантования контакта шероховатых фланцев в троичную трилемму"""
        # 1. Высокочистая полированная поверхность (Sa = 0.8 мкм <= 1.6 -> Трит = +1)
        smooth_wm = WeierstrassMandelbrotSurface(D=2.15, G=1.0e-6, seed=7)
        _, _, Z_smooth = smooth_wm.generate_surface_grid(size_xy=24, span_um=200.0, target_sa_um=0.8)
        res_smooth = smooth_wm.estimate_contact_and_sealing(Z_smooth, pressure_bar=180.0)
        self.assertEqual(res_smooth["trit"], TRIT_POS)
        self.assertEqual(res_smooth["x_offset"], 0)
        self.assertIn("ШАМПУР", res_smooth["route_name"])

        # 2. Поверхность со средней шероховатостью после плазмы (Sa = 2.8 мкм -> Трит = 0: адаптер ezdxf)
        mid_wm = WeierstrassMandelbrotSurface(D=2.35, G=8.0e-6, seed=15)
        _, _, Z_mid = mid_wm.generate_surface_grid(size_xy=24, span_um=200.0, target_sa_um=2.8)
        res_mid = mid_wm.estimate_contact_and_sealing(Z_mid, pressure_bar=180.0)
        self.assertEqual(res_mid["trit"], TRIT_NUL)
        self.assertEqual(res_mid["x_offset"], 1)
        self.assertIn("АДАПТАЦИЯ", res_mid["route_name"])

        # 3. Грубая дефектная поверхность с задирами (Sa = 8.5 мкм > 6.3 -> Трит = -1)
        rough_wm = WeierstrassMandelbrotSurface(D=2.65, G=8.0e-5, seed=99)
        _, _, Z_rough = rough_wm.generate_surface_grid(size_xy=24, span_um=200.0, target_sa_um=8.5)
        res_rough = rough_wm.estimate_contact_and_sealing(Z_rough, pressure_bar=180.0)
        self.assertEqual(res_rough["trit"], TRIT_NEG)
        self.assertEqual(res_rough["x_offset"], 2)
        self.assertIn("ВЕТО", res_rough["route_name"])

    def test_04_ternary_hdc_binding_and_orthogonality(self):
        """Проверка поразрядного троичного связывания (Binding = A * B)"""
        dim = 1000
        v_a = TernaryHypervector(dim=dim, seed=101)
        v_b = TernaryHypervector(dim=dim, seed=202)
        
        # Элементы строго в {-1, 0, 1}
        unique_a = set(np.unique(v_a.trits))
        self.assertTrue(unique_a.issubset({-1, 0, 1}))

        # Связанный вектор
        v_bound = v_a.bind(v_b)
        self.assertTrue(set(np.unique(v_bound.trits)).issubset({-1, 0, 1}))
        
        # Связанный вектор квази-ортогонален обоим исходным (сходство близко к 0)
        sim_a = abs(v_bound.similarity(v_a))
        sim_b = abs(v_bound.similarity(v_b))
        self.assertLess(sim_a, 0.15)
        self.assertLess(sim_b, 0.15)

    def test_05_ternary_hdc_bundling_similarity_preservation(self):
        """Проверка мажоритарного троичного объединения (Bundling = A + B)"""
        dim = 1000
        v_1 = TernaryHypervector(dim=dim, seed=301)
        v_2 = TernaryHypervector(dim=dim, seed=302)
        v_noise = TernaryHypervector(dim=dim, seed=999)
        
        v_bundled = TernaryHypervector.bundle([v_1, v_2])
        
        # Суммарный вектор сохраняет статистическое сходство со своими слагаемыми
        sim_1 = v_bundled.similarity(v_1)
        sim_2 = v_bundled.similarity(v_2)
        sim_noise = abs(v_bundled.similarity(v_noise))
        
        self.assertGreater(sim_1, 0.3)
        self.assertGreater(sim_2, 0.3)
        self.assertLess(sim_noise, 0.15)

    def test_06_ternary_hdc_permutation_temporal_coding(self):
        """Проверка циклического сдвига для кодирования 4D временного такта t"""
        dim = 1000
        v_0 = TernaryHypervector(dim=dim, seed=501)
        v_perm = v_0.permute(shift=10)
        
        # Переставленный вектор ортогонален исходному
        sim = abs(v_perm.similarity(v_0))
        self.assertLess(sim, 0.15)
        
        # Обратная перестановка восстанавливает точный вектор
        v_recovered = v_perm.permute(shift=-10)
        self.assertEqual(v_recovered.similarity(v_0), 1.0)

    def test_07_associative_memory(self):
        """Проверка троичной ассоциативной памяти технологических маршрутов"""
        mem = TernaryAssociativeMemory(dim=1000)
        v_lifan = TernaryHypervector(dim=1000, seed=11)
        v_nsh32 = TernaryHypervector(dim=1000, seed=22)
        v_frame = TernaryHypervector(dim=1000, seed=33)

        mem.insert("LIFAN_2V78F", v_lifan)
        mem.insert("PUMP_NSH32", v_nsh32)
        mem.insert("CHASSIS_FRAME", v_frame)

        # Запрос с небольшим шумом (инверсия 5% тритов)
        noisy_lifan_trits = v_lifan.trits.copy()
        noisy_lifan_trits[:50] = -noisy_lifan_trits[:50]
        q_vec = TernaryHypervector(1000, trits=noisy_lifan_trits)

        best_key, sim = mem.query_nearest(q_vec)
        self.assertEqual(best_key, "LIFAN_2V78F")
        self.assertGreater(sim, 0.8)

    def test_08_api_fractal_endpoints(self):
        """Проверка REST API эндпоинтов генерации фрактальных поверхностей"""
        resp = self.client.post("/api/drakon4d/fractal/generate-surface", json={
            "D": 2.20,
            "G": 1.5e-5,
            "pressure_bar": 180.0,
            "grid_size": 24
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["status"], "SUCCESS")
        self.assertIn("analysis", data)
        self.assertIn("profile_slice_um", data)
        self.assertIn("trit", data["analysis"])

    def test_09_api_hdc_endpoints(self):
        """Проверка REST API эндпоинта Ternary HDC"""
        resp_bind = self.client.post("/api/drakon4d/ternary/hdc-eval", json={
            "op": "bind",
            "dim": 500
        })
        self.assertEqual(resp_bind.status_code, 200)
        data_bind = resp_bind.get_json()
        self.assertIn("orthogonality_check_sim_A", data_bind)

        resp_bundle = self.client.post("/api/drakon4d/ternary/hdc-eval", json={
            "op": "bundle",
            "dim": 500
        })
        self.assertEqual(resp_bundle.status_code, 200)
        data_bundle = resp_bundle.get_json()
        self.assertGreater(data_bundle["similarity_to_A"], 0.25)


if __name__ == "__main__":
    unittest.main()
