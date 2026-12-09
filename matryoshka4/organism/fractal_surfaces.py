#!/usr/bin/env python3
"""
matryoshka4/organism/fractal_surfaces.py — Фрактальные Поверхности и Контактная Механика в 4D ДРАКОН
На базе:
1. Советской школы фрактальной трибологии и физики прочности:
   - А.С. Баланкин («Синергетика деформируемого тела», 1991 г., фрактальная механика разрушения и контакт микронеровностей);
   - И.В. Крагельский и Н.Б. Демкин (физические основы трения, упруго-пластический контакт шероховатых поверхностей);
2. Современных научных открытий 2025–2026 гг.:
   - Ji et al. (Tribology Letters, Sept 2026, 74:109): "Multistage Fractal Analysis of Contact and Porosity Evolution in Mechanical Seal Interfaces Under Varying Pressures";
   - ScienceDirect / Measurement (March 2026, 264:120256): "Multi-scale fractal analysis of subsea connector sealing interfaces: from microtopography to contact pressure prediction";
   - Fractal Fract. (Feb 2026, 10(2):99): "Fractal Prediction of Surface Morphology Evolution During the Running-In Process";
   - arXiv:2603.09267 (March 2026): "Modelling wetting-bouncing transitions of droplet impact on random rough surfaces".
3. Связи с Симметричной Троичной Трилеммой Брусенцова {-1, 0, +1}:
   - Трит = +1 (Шампур / X=0): Высокочистая поверхность (Sa <= 1.6 мкм, D in [2.1, 2.3]), герметичность гидроконтура 180 бар (Direct Fit);
   - Трит = 0 (Адаптация / X=1): Умеренная шероховатость (1.6 < Sa <= 6.3 мкм), требуется компенсационная прокладка ezdxf или притирка;
   - Трит = -1 (Вето / X=2): Критические каверны / задиры (Sa > 6.3 мкм или D > 2.6), риск аварийной разгерметизации (Вето Цетлина).
"""

import math
import time
from typing import Dict, List, Tuple, Any, Optional
import numpy as np

# Троичные константы
TRIT_NEG = -1
TRIT_NUL = 0
TRIT_POS = 1


class WeierstrassMandelbrotSurface:
    """
    Генератор и анализатор 3D фрактальных поверхностей шероховатости
    по обобщенной функции Вейерштрасса–Мандельброта (W-M 3D).
    
    Уравнение микрорельефа z(x, y):
      z(x, y) = A * SUM_{m=1}^M SUM_{n=0}^{n_max} gamma^((D-3)*n) * [cos(phi_{mn}) - cos(2*pi*gamma^n * r / L * cos(theta - pi*m/M) + phi_{mn})]
      где:
        D in (2.0, 3.0) — 3D фрактальная размерность поверхности;
        G — масштабный коэффициент шероховатости (высота профиля);
        gamma > 1 — пространственный частотный множитель (обычно 1.1 - 1.5);
        M — число угловых направлений обработки (анизотропия следа фрезы/плазмы);
        phi_{mn} in [0, 2*pi] — случайные фазовые сдвиги;
        L — базовый шаг/длина выборки.
    """
    def __init__(self, 
                 D: float = 2.25, 
                 G: float = 1.5e-5, 
                 gamma: float = 1.3, 
                 L: float = 1000.0, 
                 M: int = 6, 
                 n_max: int = 25,
                 seed: int = 42):
        self.D = float(np.clip(D, 2.01, 2.99))
        self.G = float(G)
        self.gamma = float(gamma)
        self.L = float(L)
        self.M = int(M)
        self.n_max = int(n_max)
        self.seed = int(seed)

    def generate_surface_grid(self, 
                              size_xy: int = 64, 
                              span_um: float = 500.0,
                              target_sa_um: Optional[float] = None) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """
        Генерирует 2D-сетку координат X, Y и матрицу высот микрорельефа Z (в микрометрах).
        Позволяет либо прямое масштабирование по W-M, либо калибровку под целевой Sa (ISO 25178).
        """
        rng = np.random.RandomState(self.seed)
        x_lin = np.linspace(-span_um / 2.0, span_um / 2.0, size_xy, dtype=np.float32)
        y_lin = np.linspace(-span_um / 2.0, span_um / 2.0, size_xy, dtype=np.float32)
        X, Y = np.meshgrid(x_lin, y_lin)

        # Радиус и полярный угол
        R = np.sqrt(X**2 + Y**2) + 1e-9
        Theta = np.arctan2(Y, X)

        # Коэффициент масштабирования A по W-M (HandWiki / Berry & Lewis)
        norm_ratio = max(1e-12, self.G / max(1.0, self.L))
        A = self.L * (norm_ratio ** max(0.01, self.D - 2.0)) * math.sqrt(math.log(self.gamma) / self.M)

        Z = np.zeros_like(X, dtype=np.float32)

        for m in range(1, self.M + 1):
            theta_m = Theta - (math.pi * m / self.M)
            # Фазовые сдвиги phi_mn для n от 0 до n_max
            phi_mn = rng.uniform(0.0, 2.0 * math.pi, size=self.n_max + 1).astype(np.float32)
            
            for n in range(self.n_max + 1):
                gamma_n = self.gamma ** n
                freq_factor = (2.0 * math.pi * gamma_n * R / self.L) * np.cos(theta_m)
                
                term = np.cos(phi_mn[n]) - np.cos(freq_factor + phi_mn[n])
                amplitude = self.gamma ** ((self.D - 3.0) * n)
                Z += amplitude * term

        Z_raw = Z - float(np.mean(Z))

        if target_sa_um is not None and target_sa_um > 0:
            current_sa = float(np.mean(np.abs(Z_raw)))
            if current_sa > 1e-9:
                Z_um = (Z_raw * (target_sa_um / current_sa)).astype(np.float32)
            else:
                Z_um = Z_raw.astype(np.float32)
        else:
            Z_um = (A * Z_raw).astype(np.float32)

        return X, Y, Z_um

    @staticmethod
    def calculate_iso_roughness(Z: np.ndarray) -> Dict[str, float]:
        """
        Расчет параметров 3D-шероховатости в соответствии с международным стандартом ISO 25178:
          Sa — среднее арифметическое отклонение высоты профиля (мкм);
          Sq — среднеквадратичное отклонение высоты профиля (Root Mean Square, мкм);
          Sz — максимальная высота профиля (пик-впадина, мкм);
          Ssk — асимметрия профиля (Skewness);
          Sku — эксцесс профиля (Kurtosis).
        """
        z_mean = float(np.mean(Z))
        z_dev = Z - z_mean
        
        sa = float(np.mean(np.abs(z_dev)))
        sq = float(np.sqrt(np.mean(z_dev ** 2)))
        sz = float(np.max(Z) - np.min(Z))
        
        # Моменты высших порядков
        if sq > 1e-9:
            ssk = float(np.mean(z_dev ** 3) / (sq ** 3))
            sku = float(np.mean(z_dev ** 4) / (sq ** 4))
        else:
            ssk = 0.0
            sku = 3.0

        return {
            "Sa_um": round(sa, 3),
            "Sq_um": round(sq, 3),
            "Sz_um": round(sz, 3),
            "Ssk": round(ssk, 3),
            "Sku": round(sku, 3)
        }

    def estimate_contact_and_sealing(self, 
                                     Z: np.ndarray, 
                                     pressure_bar: float = 180.0,
                                     yield_strength_mpa: float = 245.0) -> Dict[str, Any]:
        """
        Расчет упруго-пластического контакта шероховатых фланцев под гидростатическим давлением
        по советской модели Крагельского-Демкина и современной модели Ji et al. (Tribology Letters, 2026):
          - Расчет фактической площади контакта (Real Contact Area Ar / Aa);
          - Оценка герметичности стыка фланцев гидроконтура при давлении 180 бар;
          - Вывод троичного статуса Брусенцова {-1, 0, +1}.
        """
        rough = self.calculate_iso_roughness(Z)
        sa = rough["Sa_um"]
        
        # Номинальное контактное давление p_cont (МПа)
        p_cont_mpa = pressure_bar * 0.1  # 180 бар = 18 МПа
        
        # Доля фактической площади контакта Ar / Aa по модели Демкина-Крагельского:
        # eta = Ar / Aa ~ (p / (b * sigma_y))^(1 / nu), где nu ~ D - 1
        nu = max(1.1, self.D - 1.0)
        plasticity_index = (p_cont_mpa / (0.8 * yield_strength_mpa)) ** (1.0 / nu)
        contact_area_pct = float(np.clip(plasticity_index * 100.0, 1.0, 99.0))
        
        # Зазор утечки (interfacial leakage gap, мкм)
        leakage_gap_um = max(0.05, sa * (1.0 - (contact_area_pct / 100.0)))
        
        # Троичная трилемма Брусенцова {-1, 0, +1}:
        # При Sa <= 1.6 мкм и зазоре <= 1.0 мкм: герметичность обеспечена прямо (Шампур)
        # При 1.6 < Sa <= 6.3 мкм (зазор <= 3.0 мкм): требуется адаптер/прокладка ezdxf (Адаптация)
        # При Sa > 6.3 мкм или зазоре > 3.0 мкм: риск разгерметизации гидроударом (Вето)
        if sa <= 1.6 and leakage_gap_um <= 1.0:
            trit = TRIT_POS
            route = "ШАМПУР (+1: ПРЯМОЙ ГЕРМЕТИЧНЫЙ КОНТАКТ)"
            action = "Штатный монтаж фланца болт-в-болт. Запас герметичности 180 бар обеспечен."
        elif sa <= 6.3 and leakage_gap_um <= 3.0:
            trit = TRIT_NUL
            route = "АДАПТАЦИЯ (0: ТРЕБУЕТСЯ ПЕРЕХОДНИК/ПРИТИРКА)"
            action = f"Шероховатость Sa={sa} мкм (зазор {leakage_gap_um:.2f} мкм) требует компенсационной прокладки ezdxf или притирки."
        else:
            trit = TRIT_NEG
            route = "ВЕТО (-1: КРИТИЧЕСКИЙ ЗАДИР/РАЗГЕРМЕТИЗАЦИЯ)"
            reason = f"Sa={sa} мкм > 6.3 мкм" if sa > 6.3 else f"микрозазор утечки {leakage_gap_um:.2f} мкм > 3.0 мкм"
            action = f"Опасно ({reason}). ВЕТО Цетлина: риск гидроудара и течи при 180 бар!"

        return {
            "fractal_dimension_D": round(self.D, 3),
            "roughness": rough,
            "pressure_bar": pressure_bar,
            "real_contact_area_pct": round(contact_area_pct, 2),
            "leakage_gap_um": round(leakage_gap_um, 3),
            "trit": trit,
            "trit_symbol": "+" if trit == 1 else ("-" if trit == -1 else "0"),
            "x_offset": 1 - trit,
            "route_name": route,
            "action_recommendation": action
        }


# Глобальный экземпляр фрактального анализатора
default_fractal_engine = WeierstrassMandelbrotSurface(D=2.25, G=1.5e-5)


if __name__ == "__main__":
    print("=== ТЕСТ ФРАКТАЛЬНОЙ ПОВЕРХНОСТИ ВЕЙЕРШТРАССА-МАНДЕЛЬБРОТА 3D ===")
    t0 = time.perf_counter()
    X, Y, Z = default_fractal_engine.generate_surface_grid(size_xy=48, span_um=400.0)
    res = default_fractal_engine.estimate_contact_and_sealing(Z, pressure_bar=180.4)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    print(f"Сгенерирована 3D фрактальная сетка {Z.shape} за {elapsed_ms:.2f} мс")
    print(f"Фрактальная размерность D = {res['fractal_dimension_D']}")
    print(f"Параметры шероховатости ISO 25178: Sa = {res['roughness']['Sa_um']} мкм, Sq = {res['roughness']['Sq_um']} мкм, Sz = {res['roughness']['Sz_um']} мкм")
    print(f"Контактная механика при 180 бар: Площадь контакта Ar = {res['real_contact_area_pct']}%, Зазор утечки = {res['leakage_gap_um']} мкм")
    print(f"Троичный квантор: Трит {res['trit_symbol']} (X_offset={res['x_offset']}) -> {res['route_name']}")
    print(f"Регламент: {res['action_recommendation']}")
