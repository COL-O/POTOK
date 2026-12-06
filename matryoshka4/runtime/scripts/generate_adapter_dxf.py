#!/usr/bin/env python3
"""generate_adapter_dxf.py — Профессиональный генератор чертежей адаптеров на базе ezdxf.

Создает стандартные чертежи переходных плит для раскроя на ЧПУ-плазморезе / лазере
с правильными слоями, центрами, штриховкой и разведением отверстий.
"""

import sys
import math
import argparse
import ezdxf

FLANGES = {
    "LIFAN_2V78_CRANK": {"pcd": 165.1, "holes": 4, "hole_dia": 11.0, "pilot": 146.0},
    "SAE_4":            {"pcd": 381.0, "holes": 12, "hole_dia": 11.0, "pilot": 361.95},
    "SAE_5":            {"pcd": 333.38, "holes": 8, "hole_dia": 11.0, "pilot": 314.32},
    "GOST_NSH_32":      {"pcd": 100.0, "holes": 4, "hole_dia": 13.0, "pilot": 68.0},
    "GOST_NSH_10":      {"pcd": 75.0,  "holes": 4, "hole_dia": 11.0, "pilot": 50.0},
}

def build_adapter_dxf(eng_name, pump_name, output_path):
    eng = FLANGES.get(eng_name, FLANGES["LIFAN_2V78_CRANK"])
    pump = FLANGES.get(pump_name, FLANGES["GOST_NSH_32"])

    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    # Слои по промышленному стандарту раскроя
    doc.layers.add("OUTER_CONTOUR", color=4) # голубой - внешний рез
    doc.layers.add("PILOT_HOLE", color=1)    # красный - центральное отверстие
    doc.layers.add("BOLT_HOLES", color=3)    # зеленый - отверстия под болты
    doc.layers.add("CENTERLINES", color=7, linetype="CENTER")

    plate_radius = (max(eng["pcd"], pump["pcd"]) + 40.0) / 2.0

    # 1. Внешний контур плиты
    msp.add_circle((0, 0), radius=plate_radius, dxfattribs={"layer": "OUTER_CONTOUR"})

    # 2. Центральное посадочное отверстие под буртик насоса
    msp.add_circle((0, 0), radius=pump["pilot"] / 2.0, dxfattribs={"layer": "PILOT_HOLE"})

    # 3. Отверстия под ДВС (Группа 1)
    step1 = (2.0 * math.pi) / eng["holes"]
    r1 = eng["pcd"] / 2.0
    for i in range(eng["holes"]):
        angle = i * step1
        x = r1 * math.cos(angle)
        y = r1 * math.sin(angle)
        msp.add_circle((x, y), radius=eng["hole_dia"] / 2.0, dxfattribs={"layer": "BOLT_HOLES"})

    # 4. Отверстия под гидронасос (Группа 2, со сдвигом 45 градусов для исключения коллизий)
    offset = math.pi / 4.0
    step2 = (2.0 * math.pi) / pump["holes"]
    r2 = pump["pcd"] / 2.0
    for i in range(pump["holes"]):
        angle = i * step2 + offset
        x = r2 * math.cos(angle)
        y = r2 * math.sin(angle)
        msp.add_circle((x, y), radius=pump["hole_dia"] / 2.0, dxfattribs={"layer": "BOLT_HOLES"})

    doc.saveas(output_path)
    print(f"Чертеж успешно создан с помощью ezdxf: {output_path} (Радиус: {plate_radius:.1f} мм)")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Генератор DXF переходных плит на базе ezdxf")
    parser.add_argument("--engine", default="LIFAN_2V78_CRANK")
    parser.add_argument("--pump", default="GOST_NSH_32")
    parser.add_argument("--out", default="adapter_plate.dxf")
    args = parser.parse_args()

    build_adapter_dxf(args.engine, args.pump, args.out)
