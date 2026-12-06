#!/usr/bin/env python3
"""inventree_bridge.py — Автоматическая синхронизация Catena-X (tb-core) в InvenTree.

Забирает цифровые паспорта компонентов из tb-core (:3300) и создает/обновляет
соответствующие позиции в каталоге InvenTree (:8001).
"""

import os
import sys
import json
import base64
import urllib.request

TB_CORE_URL = os.environ.get("TB_CORE_URL", "http://localhost:3300")
INVENTREE_URL = os.environ.get("INVENTREE_URL", "http://localhost:8001")
AUTH_BASIC = base64.b64encode(b"admin:admin123").decode()

headers = {
    "Authorization": f"Basic {AUTH_BASIC}",
    "Content-Type": "application/json",
    "User-Agent": "POTOK-InvenTreeBridge/4.0",
}

def get_passports():
    with urllib.request.urlopen(f"{TB_CORE_URL}/api/v1/passports") as r:
        return json.loads(r.read().decode()).get("items", [])

def get_existing_parts():
    req = urllib.request.Request(f"{INVENTREE_URL}/api/part/", headers=headers)
    with urllib.request.urlopen(req) as r:
        items = json.loads(r.read().decode())
        return {item["IPN"]: item for item in items if item.get("IPN")}

def sync():
    passports = get_passports()
    existing = get_existing_parts()
    print(f"=== СИНХРОНИЗАЦИЯ: {len(passports)} узлов tb-core -> InvenTree (:8001) ===")

    for p in passports:
        ipn = p["catena_id"]
        payload = {
            "name": p["name"],
            "IPN": ipn,
            "description": f"Категория: {p['category']} | Состояние: {p['condition']} ({p['condition_percent']}%) | Плечо: {p['distance_km']} км ({p['location']})",
            "component": True,
            "salable": True,
            "active": True,
        }

        if ipn in existing:
            part_id = existing[ipn]["pk"]
            req = urllib.request.Request(f"{INVENTREE_URL}/api/part/{part_id}/", data=json.dumps(payload).encode(), headers=headers, method="PATCH")
            with urllib.request.urlopen(req) as r:
                res = json.loads(r.read().decode())
                print(f"[ОБНОВЛЁН] InvenTree Part ID {res['pk']}: {res['name']} (IPN: {res['IPN']})")
        else:
            req = urllib.request.Request(f"{INVENTREE_URL}/api/part/", data=json.dumps(payload).encode(), headers=headers, method="POST")
            with urllib.request.urlopen(req) as r:
                res = json.loads(r.read().decode())
                print(f"[СОЗДАН] InvenTree Part ID {res['pk']}: {res['name']} (IPN: {res['IPN']})")

    print("=== Синхронизация Catena-X -> InvenTree завершена успешно ===")

if __name__ == "__main__":
    sync()
