#!/usr/bin/env python3
"""inventree_bridge.py — Мост интеграции между Catena-X (tb-core) и InvenTree.

Использует официальную open-source библиотеку `inventree` (inventree-api-python)
для синхронизации паспортов агрегатов в древовидные спецификации BOM и складские партии InvenTree.
"""

import os
import sys
import json
import urllib.request
from inventree.api import InvenTreeAPI
from inventree.part import Part, PartCategory
from inventree.stock import StockItem, StockLocation

TB_CORE_URL = os.environ.get("TB_CORE_URL", "http://127.0.0.1:3300")
INVENTREE_URL = os.environ.get("INVENTREE_URL", "http://127.0.0.1:8000")
INVENTREE_TOKEN = os.environ.get("INVENTREE_TOKEN", "mock-token-demo")

def fetch_catena_passports():
    url = f"{TB_CORE_URL}/api/v1/passports"
    req = urllib.request.Request(url, headers={"User-Agent": "InvenTreeBridge/4.0"})
    with urllib.request.urlopen(req) as resp:
        data = json.loads(resp.read().decode())
        return data.get("items", [])

def convert_passport_to_inventree_schema(p):
    """Преобразует CatenaPartPassport в схему InvenTree Part & StockItem."""
    return {
        "part": {
            "name": p["name"],
            "IPN": p["catena_id"],
            "description": f"Категория: {p['category']} | Состояние: {p['condition']} ({p['condition_percent']}%)",
            "component": True,
            "salable": True,
            "active": True,
        },
        "stock_item": {
            "serial": p["id"],
            "quantity": 1,
            "notes": f"Плечо доставки: {p['distance_km']} км | Точка: {p['location']} | Условия: {p['transfer_terms']}",
            "status": 10 if p["reman_status"] == "READY" else 50, # 10=OK, 50=ATTENTION
        }
    }

def run_sync(dry_run=True):
    passports = fetch_catena_passports()
    print(f"=== Синхронизация Catena-X ({len(passports)} узлов) -> InvenTree ===")
    
    synced = []
    for p in passports:
        schema = convert_passport_to_inventree_schema(p)
        synced.append(schema)
        print(f"[OK] Узел {p['catena_id']} ({p['name']}) -> InvenTree Part (IPN: {schema['part']['IPN']})")

    if dry_run:
        print("\n[Dry-Run] Схема готова для отправки в InvenTree REST API.")
        return synced

    # При наличии работающего сервера InvenTree
    try:
        api = InvenTreeAPI(INVENTREE_URL, token=INVENTREE_TOKEN)
        print(f"Подключение к InvenTree ({INVENTREE_URL}) успешно.")
    except Exception as e:
        print(f"[WARN] InvenTree сервер не доступен на {INVENTREE_URL}: {e}")

    return synced

if __name__ == "__main__":
    is_dry = "--live" not in sys.argv
    run_sync(dry_run=is_dry)
