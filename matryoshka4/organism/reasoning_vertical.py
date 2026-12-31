# -*- coding: utf-8 -*-
"""Проверяемый вертикальный срез рассуждения «из данных», а не из демо.

Этот модуль не придумывает ни датчик, ни таблицу истинности. Он принимает
только явно присланные пользователем observations/examples и запускает уже
существующие в проекте алгоритмы:

* ``gmdh_formula.GMDH`` — советская МГУА/ГМДХ Ивахненко, рост квадратичной
  формулы по замерам;
* ``tsetlin_machine.TsetlinMachine`` — машина Цетлина, логические клависулы
  по помеченным примерам.

Оба алгоритма проверяются на отложенной выборке. Формула/правило — это
аппроксимация по данным пользователя, а не доказанный физический закон и не
внешняя валидация. При недостаточных данных или хуже базовой стратегии ответ
остаётся ``hypothesis`` (честный ноль), а не маскируется демонстрационным
прогоном.

Обычные вопросы проходят через ``nature_bridge.synthesize_answer`` без
изменения текста. Опциональный ``explain=True`` добавляет трассу: тип знания
из ``method_registry``, провенанс/вердикт сборки, а для честного нуля —
read-only результат ДСМ; для вопроса о противоречии — read-only иммунитет.
"""
from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np


# ── общий контракт результата ────────────────────────────────────────
def _knowledge(question: str) -> Tuple[str, Dict[str, Any]]:
    """Навигационная метка реестра; она не выдаётся за выполненный метод."""
    try:
        try:
            from .method_registry import knowledge_type, route
        except ImportError:  # pragma: no cover — flat mode
            from method_registry import knowledge_type, route
        kt = knowledge_type(question)
        rt = route(question)
        return kt, {"methods": rt.get("methods") or [],
                    "facets": rt.get("facets") or []}
    except Exception as exc:  # noqa: BLE001 — навигация необязательна для расчёта
        return "fact", {"methods": [], "facets": [],
                        "error": str(exc)[:160]}


def _result(question: str, kind: str, status: str, answer: str, *,
            metrics: Dict[str, Any], operator: Dict[str, Any],
            provenance: str, confidence: float, basis: str, verdict: str,
            reasoning: Dict[str, Any]) -> Dict[str, Any]:
    kt, route = _knowledge(question)
    confirmed = status in ("numeric", "rule")
    return {
        "question": question,
        "status": status,
        "answer": answer,
        "source": provenance,
        "bridge": None,
        "quote": None,
        "candidates": [],
        "dict": None,
        "facts": [],
        "link": None,
        "knowledge_type": kt,
        "route": {**route, "note": (
            "навигационная метка method_registry; вычисление выполнено "
            + kind)},
        "operator": operator,
        "metrics": metrics,
        "reasoning": reasoning,
        "contract": {
            "answer": bool(answer.strip()),
            "provenance": provenance if confirmed else "",
            "confidence": float(confidence) if confirmed else 0.0,
            "confidence_basis": basis,
            "status": status,
            "verification": {
                "tier1": None,
                "tier1_скор": None,
                "цитата/вопрос": 0.0,
                "сигналы": [],
                "поле_ромашек": None,
                "термин": "",
                "value_meaning": "not_applicable",
                "вердикт": verdict,
            },
            "validation": metrics,
        },
    }


def _failure(question: str, kind: str, message: str) -> Dict[str, Any]:
    """Ошибка данных не заменяется синтетическим датчиком или примером."""
    safe = str(message or "недостаточно данных")[:300]
    answer = (
        f"Статус 0: не удалось построить {kind} по присланным данным — "
        f"{safe}. Демонстрационные данные не подставляются."
    )
    return _result(
        question, kind, "hypothesis", answer,
        metrics={"error": safe, "data_source": "user-supplied"},
        operator={"name": kind, "called": False, "score": None,
                  "role": "данные не прошли проверку"},
        provenance="",
        confidence=0.0,
        basis="данные недоступны или некорректны",
        verdict="честный ноль: нет достаточных данных",
        reasoning={"vertical": kind, "data_source": "user-supplied",
                   "steps": [{"step": "validate_data", "ok": False,
                              "detail": safe}],
                   "limitations": ["демонстрационные данные не используются"]},
    )


def _number(value: Any, name: str) -> float:
    if isinstance(value, (bool, np.bool_)):
        raise ValueError(f"{name} должен быть числом, а не булевым значением")
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} должен быть числом") from None
    if not math.isfinite(v):
        raise ValueError(f"{name} должен быть конечным числом")
    return v


def _int_setting(payload: Dict[str, Any], key: str, default: int,
                 low: int, high: int) -> int:
    try:
        value = int(payload.get(key, default))
    except (TypeError, ValueError):
        raise ValueError(f"{key} должен быть целым числом") from None
    if value < low or value > high:
        raise ValueError(f"{key} должен быть в диапазоне {low}..{high}")
    return value


def _float_setting(payload: Dict[str, Any], key: str, default: float,
                   low: float, high: float) -> float:
    try:
        value = float(payload.get(key, default))
    except (TypeError, ValueError):
        raise ValueError(f"{key} должен быть числом") from None
    if not math.isfinite(value) or value < low or value > high:
        raise ValueError(f"{key} должен быть в диапазоне {low}..{high}")
    return value


def _arrays(payload: Dict[str, Any], key: str = "observations"
            ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Читаем rows формата {x1,x2,y} или колонки {x1:[...],...}."""
    raw = payload.get(key)
    if raw is None and key == "observations":
        raw = payload.get("rows")
    columnar = None
    if raw is None and all(k in payload for k in ("x1", "x2", "y")):
        columnar = payload
    elif isinstance(raw, dict) and all(k in raw for k in ("x1", "x2", "y")):
        columnar, raw = raw, None
    if columnar is not None:
        try:
            columns = [columnar[k] for k in ("x1", "x2", "y")]
            if not all(isinstance(c, (list, tuple)) for c in columns):
                raise TypeError
            if not (len(columns[0]) == len(columns[1]) == len(columns[2])):
                raise ValueError(
                    "колонки x1, x2 и y должны иметь одинаковую длину")
            raw = [{"x1": a, "x2": b, "y": c}
                   for a, b, c in zip(*columns)]
        except (KeyError, TypeError):
            raise ValueError(
                "замеры должны быть объектами {x1,x2,y} или колонками x1/x2/y"
            ) from None
    if not isinstance(raw, (list, tuple)):
        raise ValueError(f"нужен массив {key}")
    if len(raw) > 2000:
        raise ValueError("не более 2000 замеров за один запрос")
    if not raw:
        raise ValueError("массив замеров пуст")
    if not all(isinstance(row, dict) for row in raw):
        raise ValueError(
            "замеры должны быть объектами {x1,x2,y} или колонками x1/x2/y")
    try:
        x1 = [_number(row["x1"], "x1") for row in raw]
        x2 = [_number(row["x2"], "x2") for row in raw]
        y = [_number(row["y"], "y") for row in raw]
    except KeyError as exc:
        raise ValueError(f"в каждой замере нужны x1, x2, y: {exc}") from None
    return (np.asarray(x1, dtype=np.float64),
            np.asarray(x2, dtype=np.float64),
            np.asarray(y, dtype=np.float64))


def _numeric_validation(payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    raw = payload.get("validation", payload.get("validation_observations"))
    if raw is None:
        return None
    if isinstance(raw, dict) and not any(k in raw for k in ("x1", "x2", "y")):
        raw = {"observations": raw.get("observations", raw.get("rows", []))}
    if isinstance(raw, list):
        raw = {"observations": raw}
    if not isinstance(raw, dict):
        raise ValueError("validation должен содержать замеры")
    return raw


def _split_numeric(x1: np.ndarray, x2: np.ndarray, y: np.ndarray,
                   fraction: float, seed: int
                   ) -> Tuple[np.ndarray, np.ndarray, np.ndarray,
                              np.ndarray, np.ndarray, np.ndarray]:
    n = len(y)
    if n < 12:
        raise ValueError("для отложенной проверки нужно не менее 12 замеров")
    rng = np.random.default_rng(seed)
    order = rng.permutation(n)
    n_val = max(2, int(round(n * fraction)))
    n_val = min(n_val, n - 8)  # не менее восьми на обучение
    if n_val < 2 or n - n_val < 8:
        raise ValueError("не хватает замеров для train/validation")
    va, tr = order[:n_val], order[n_val:]
    return (x1[tr], x2[tr], y[tr], x1[va], x2[va], y[va])


def _relative_confidence(mse: float, baseline: float) -> float:
    """Относительное улучшение MSE, а не вероятность истинности формулы."""
    if baseline <= 1e-15:
        return 1.0 if mse <= 1e-15 else 0.0
    return round(max(0.0, min(1.0, 1.0 - mse / baseline)), 4)


def _numeric_answer(question: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    try:
        from .gmdh_formula import GMDH
    except ImportError:  # pragma: no cover — flat mode
        from gmdh_formula import GMDH

    try:
        x1, x2, y = _arrays(payload)
        validation = _numeric_validation(payload)
        seed = _int_setting(payload, "seed", 0, 0, 2**31 - 1)
        fraction = _float_setting(payload, "validation_fraction", 0.25,
                                  0.1, 0.5)
        if validation is None:
            tr1, tr2, ty, va1, va2, vy = _split_numeric(
                x1, x2, y, fraction, seed)
            n_train, n_validation = len(ty), len(vy)
        else:
            tr1, tr2, ty = x1, x2, y
            va1, va2, vy = _arrays(validation)
            n_train, n_validation = len(ty), len(vy)
            if n_train < 8 or n_validation < 2:
                raise ValueError(
                    "нужно не менее 8 обучающих и 2 проверочных замеров")

        top_k = _int_setting(payload, "top_k", 4, 1, 32)
        max_layers = _int_setting(payload, "max_layers", 3, 1, 5)
        noise_var = _float_setting(payload, "noise_var", 0.0, 0.0, 1e6)
        model = GMDH(top_k=top_k, max_layers=max_layers,
                     noise_var=noise_var, seed=seed)
        model.fit(tr1, tr2, ty)
        if getattr(model, "best_id", None) is None:
            raise ValueError("ГМДХ не построила ни одного узла")
        pred = np.atleast_1d(np.asarray(
            model.predict(va1, va2), dtype=np.float64))
        if pred.shape != vy.shape or not np.isfinite(pred).all():
            raise ValueError("модель вернула некорректные предсказания")

        # База обучается только на той же обучающей доле, что и ГМДХ.
        train_a = np.column_stack([np.ones(n_train), tr1, tr2])
        coef, *_ = np.linalg.lstsq(train_a, ty, rcond=None)
        val_a = np.column_stack([np.ones(n_validation), va1, va2])
        linear_pred = val_a @ coef
        linear_mse = float(np.mean((linear_pred - vy) ** 2))
        mean_mse = float(np.mean((np.mean(ty) - vy) ** 2))
        baseline = min(linear_mse, mean_mse)
        mse = float(np.mean((pred - vy) ** 2))
        if not all(math.isfinite(v) for v in (mse, linear_mse, mean_mse)):
            raise ValueError("не удалось посчитать ошибку на отложенной выборке")
        supported = mse < baseline
        confidence = _relative_confidence(mse, baseline) if supported else 0.0
        formula = model.formula()
        if not formula:
            raise ValueError("ГМДХ не вернула читаемую формулу")
        history = []
        for item in model.history:
            clean = dict(item)
            if "best_val" in clean and not math.isfinite(float(clean["best_val"])):
                clean["best_val"] = None
            history.append(clean)
        metrics = {
            "data_source": "user-supplied",
            "n_train": int(n_train), "n_validation": int(n_validation),
            "mse_validation": round(mse, 10),
            "mse_linear_baseline": round(linear_mse, 10),
            "mse_mean_baseline": round(mean_mse, 10),
            "relative_improvement": round(1.0 - mse / baseline, 6)
            if baseline > 1e-15 else (1.0 if mse <= 1e-15 else 0.0),
            "layers_grown": len(model.history),
            "candidates": int(model.n_candidates),
            "chain_nodes": len(model._chain_nodes(model.best_id)),
            "formula_chars": len(formula),
            "deploy_bytes": int(model.deploy_bytes()),
            "noise_var": noise_var,
            "seed": seed,
            "history": history,
            "supported_on_holdout": bool(supported),
        }
        status = "numeric" if supported else "hypothesis"
        if supported:
            answer = (
                "МГУА/ГМДХ Ивахненко выросла формулу из ваших замеров "
                "(не из демо-датчика).\n"
                f"Формула: {formula}\n"
                f"Отложенная проверка: {n_validation} замеров, MSE={mse:.6g}; "
                f"лучшая базовая ошибка={baseline:.6g}. "
                "Это аппроксимация по присланным данным, а не доказанный "
                "физический закон."
            )
            verdict = (f"проверена на отложенной выборке: MSE={mse:.6g} "
                       f"против базовой {baseline:.6g}")
            basis = ("относительное снижение MSE на отложенной выборке; "
                     "это не вероятность истинности")
            provenance = "пользовательские замеры + GMDH + holdout"
        else:
            answer = (
                "Предположение, а не подтверждённая формула: ГМДХ построила "
                f"формулу {formula}, но её MSE на отложенных замерах "
                f"({mse:.6g}) не лучше базовой ошибки ({baseline:.6g}). "
                "Формулу не выдаём за закон."
            )
            verdict = "на holdout формула не превзошла базовую стратегию"
            basis = "модель не подтвердилась на отложенных данных"
            provenance = ""
        reasoning = {
            "vertical": "gmdh", "data_source": "user-supplied",
            "steps": [
                {"step": "validate_data", "ok": True,
                 "detail": f"{n_train} train / {n_validation} validation"},
                {"step": "fit_gmdh", "ok": True,
                 "detail": f"{len(model.history)} слоёв, {model.n_candidates} кандидатов"},
                {"step": "holdout", "ok": bool(supported),
                 "detail": f"MSE={mse:.6g}; baseline={baseline:.6g}"},
            ],
            "limitations": [
                "квадратичный базис ГМДХ, не универсальный физический закон",
                "уверенность — относительное улучшение MSE, не вероятность",
            ],
        }
        return _result(
            question, "gmdh", status, answer, metrics=metrics,
            operator={"name": "gmdh", "called": True,
                      "score": confidence,
                      "role": "рост формулы по явно присланным замерам"},
            provenance=provenance, confidence=confidence, basis=basis,
            verdict=verdict, reasoning=reasoning)
    except Exception as exc:  # noqa: BLE001 — плохие данные => честный ноль
        return _failure(question, "gmdh", str(exc))


# ── правило из явно помеченных примеров ──────────────────────────────
def _binary(value: Any, name: str) -> int:
    v = _number(value, name)
    if v not in (0.0, 1.0):
        raise ValueError(f"{name} должен быть 0 или 1")
    return int(v)


def _rule_arrays(payload: Dict[str, Any], key: str = "examples"
                 ) -> Tuple[np.ndarray, np.ndarray, List[str]]:
    """examples: [{features:[...], label:0|1}] или колонки features/labels."""
    raw = payload.get(key)
    if raw is None and key == "examples":
        raw = payload.get("examples") or payload.get("rows")
    if raw is None and "features" in payload and "labels" in payload:
        raw = payload
    if not isinstance(raw, (list, tuple, dict)) or not raw:
        raise ValueError(f"нужен непустой массив {key}")
    if isinstance(raw, (list, tuple)) and len(raw) > 500:
        raise ValueError("не более 500 помеченных примеров за запрос")

    # Колонки: {"features": [[...], ...], "labels": [0, 1, ...]}.
    if isinstance(raw, dict):
        features_raw = raw.get("features")
        labels_raw = raw.get("labels")
        if not isinstance(features_raw, list) or not isinstance(labels_raw, list):
            raise ValueError("features и labels должны быть массивами")
        if len(features_raw) > 500:
            raise ValueError("не более 500 помеченных примеров за запрос")
        if len(features_raw) != len(labels_raw) or not features_raw:
            raise ValueError("features и labels должны иметь одинаковую длину")
        rows = [{"features": f, "label": y}
                for f, y in zip(features_raw, labels_raw)]
    else:
        rows = list(raw)

    normalized: List[Dict[str, Any]] = []
    names: Optional[List[str]] = None
    supplied_names = payload.get("feature_names")
    if supplied_names is not None:
        if not isinstance(supplied_names, (list, tuple)) or not supplied_names:
            raise ValueError("feature_names должен быть непустым массивом")
        names = [str(x) for x in supplied_names]
        if len(set(names)) != len(names):
            raise ValueError("feature_names должны быть уникальными")

    for row in rows:
        if isinstance(row, dict):
            features = row.get("features")
            label = row.get("label", row.get("y"))
        elif isinstance(row, (list, tuple)) and len(row) == 2:
            features, label = row
        else:
            raise ValueError("каждый пример должен содержать features и label")
        if label is None:
            raise ValueError("в каждом примере нужен label 0 или 1")
        y = _binary(label, "label")
        if isinstance(features, dict):
            if names is None:
                names = sorted(str(k) for k in features)
            try:
                vals = [features[name] for name in names]
            except KeyError:
                raise ValueError("features не содержат все feature_names") from None
            if set(features) != set(names):
                raise ValueError("features и feature_names должны совпадать")
        elif isinstance(features, (list, tuple)):
            vals = list(features)
            if names is None:
                names = [f"x{i + 1}" for i in range(len(vals))]
            elif len(vals) != len(names):
                raise ValueError("число признаков не равно feature_names")
        else:
            raise ValueError("features должен быть массивом или объектом")
        if not vals or len(vals) > 16:
            raise ValueError("нужно от 1 до 16 бинарных признаков")
        if names is None or len(vals) != len(names):
            raise ValueError("все примеры должны иметь одинаковое число признаков")
        normalized.append({"x": [_binary(v, f"feature {name}")
                                 for v, name in zip(vals, names)],
                           "y": y})

    if names is None:
        names = []
    X = np.asarray([r["x"] for r in normalized], dtype=np.uint8)
    y = np.asarray([r["y"] for r in normalized], dtype=np.int64)
    if X.shape[1] != len(names):
        raise ValueError("несогласованные признаки в примерах")
    return X, y, names


def _rule_validation(payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    raw = payload.get("validation_examples", payload.get("validation"))
    if raw is None:
        return None
    if isinstance(raw, list):
        return {"examples": raw}
    if isinstance(raw, dict):
        return raw
    raise ValueError("validation_examples должен быть массивом примеров")


def _split_rule(X: np.ndarray, y: np.ndarray, fraction: float, seed: int
                ) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    if len(y) < 8:
        raise ValueError("для правила нужно не менее 8 помеченных примеров")
    if set(int(v) for v in y) != {0, 1}:
        raise ValueError("в обучающих примерах нужны оба класса 0 и 1")
    rng = np.random.default_rng(seed)
    train: List[int] = []
    valid: List[int] = []
    for label in (0, 1):
        idx = np.flatnonzero(y == label)
        if len(idx) < 2:
            raise ValueError("каждый класс должен иметь хотя бы 2 примера")
        rng.shuffle(idx)
        n_val = max(1, int(round(len(idx) * fraction)))
        n_val = min(n_val, len(idx) - 1)  # хотя бы один train у класса
        valid.extend(int(i) for i in idx[:n_val])
        train.extend(int(i) for i in idx[n_val:])
    if len(train) < 4 or len(valid) < 2:
        raise ValueError("не хватает примеров для train/validation")
    rng.shuffle(train)
    rng.shuffle(valid)
    tr, va = np.asarray(train, dtype=int), np.asarray(valid, dtype=int)
    return X[tr], y[tr], X[va], y[va]


def _readable_clauses(tm: Any, names: Sequence[str]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for j, clause in enumerate(tm.clause_strings()):
        def replace(match: re.Match) -> str:
            neg, number = match.group(1), int(match.group(2))
            if number < 1 or number > len(names):
                return match.group(0)
            return f"{neg}{names[number - 1]}"
        readable = re.sub(r"(¬?)x(\d+)", replace, clause)
        out.append({"team": 1 if j % 2 == 0 else 0,
                    "clause": readable})
    return out


def _rule_answer(question: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    try:
        from .tsetlin_machine import TsetlinMachine
    except ImportError:  # pragma: no cover — flat mode
        from tsetlin_machine import TsetlinMachine

    try:
        X, y, names = _rule_arrays(payload)
        validation = _rule_validation(payload)
        seed = _int_setting(payload, "seed", 0, 0, 2**31 - 1)
        fraction = _float_setting(payload, "validation_fraction", 0.25,
                                  0.1, 0.5)
        if validation is None:
            xt, yt, xv, yv = _split_rule(X, y, fraction, seed)
        else:
            xt, yt = X, y
            validation_payload = dict(validation)
            validation_payload.setdefault("feature_names", names)
            xv, yv, validation_names = _rule_arrays(validation_payload)
            if validation_names != names:
                raise ValueError("feature_names в validation не совпадают")
            if len(yt) < 4 or len(yv) < 2 or set(int(v) for v in yt) != {0, 1}:
                raise ValueError("нужны оба класса и достаточные train/validation")
        n_clauses = _int_setting(payload, "n_clauses", 8, 2, 32)
        epochs = _int_setting(payload, "epochs", 30, 1, 200)
        s = _float_setting(payload, "s", 2.0, 0.1, 100.0)
        T = _float_setting(payload, "T", 4.0, 0.1, 1000.0)
        tm = TsetlinMachine(n_bits=X.shape[1], n_clauses=n_clauses,
                            s=s, T=T, seed=seed)
        tm.partial_fit(xt, yt, epochs=epochs)
        pred = tm.predict(xv)
        accuracy = float(np.mean(pred == yv))
        majority = int(np.mean(yt) >= 0.5)
        baseline_accuracy = float(np.mean((np.full(len(yv), majority)) == yv))
        # Равный majority-базис не считается доказательством полезного правила.
        supported = accuracy > baseline_accuracy or (
            accuracy == 1.0 and baseline_accuracy < 1.0)
        confidence = accuracy if supported else 0.0
        clauses = _readable_clauses(tm, names)
        rule_text = "; ".join(
            f"класс {c['team']}: {c['clause']}" for c in clauses[:8])
        if not rule_text:
            rule_text = "клависул не извлечено"
        metrics = {
            "data_source": "user-supplied",
            "n_train": int(len(yt)), "n_validation": int(len(yv)),
            "n_features": int(X.shape[1]), "feature_names": names,
            "accuracy_validation": round(accuracy, 6),
            "correct_validation": int(np.sum(pred == yv)),
            "baseline_accuracy": round(baseline_accuracy, 6),
            "majority_class": majority,
            "epochs": epochs, "seed": seed,
            "state_bytes": int(tm.state_bytes),
            "supported_on_holdout": bool(supported),
        }
        status = "rule" if supported else "hypothesis"
        if supported:
            answer = (
                "Машина Цетлина извлекла логические клависулы из ваших "
                "помеченных примеров (без градиентов).\n"
                f"Правила: {rule_text}\n"
                f"Отложенная проверка: {int(np.sum(pred == yv))}/{len(yv)} "
                f"верно ({accuracy:.1%}); majority-базис — "
                f"{baseline_accuracy:.1%}. Это правило по присланным данным, "
                "а не общий закон."
            )
            verdict = (f"holdout accuracy={accuracy:.4f}; "
                       f"majority baseline={baseline_accuracy:.4f}")
            basis = "доля верных ответов на отложенных примерах, не вероятность"
            provenance = "пользовательские примеры + TsetlinMachine + holdout"
        else:
            answer = (
                "Предположение, а не подтверждённое правило: извлечены "
                f"клависулы {rule_text}. На отложенных примерах точность "
                f"{accuracy:.1%} не превзошла majority-базис "
                f"{baseline_accuracy:.1%}; общий закон не утверждаю."
            )
            verdict = "правило не превзошло majority-базис на holdout"
            basis = "правило не подтвердилось на отложенных примерах"
            provenance = ""
        reasoning = {
            "vertical": "tsetlin", "data_source": "user-supplied",
            "steps": [
                {"step": "validate_data", "ok": True,
                 "detail": f"{len(yt)} train / {len(yv)} validation, {len(names)} признаков"},
                {"step": "fit_tsetlin", "ok": True,
                 "detail": f"{n_clauses} клависул, {epochs} эпох"},
                {"step": "holdout", "ok": bool(supported),
                 "detail": f"accuracy={accuracy:.4f}; baseline={baseline_accuracy:.4f}"},
            ],
            "limitations": [
                "бинарные признаки и пометки должны быть корректны",
                "клависулы описывают только присланные примеры",
            ],
        }
        return _result(
            question, "tsetlin", status, answer, metrics=metrics,
            operator={"name": "tsetlin", "called": True,
                      "score": confidence,
                      "role": "индукция логических правил из помеченных примеров"},
            provenance=provenance, confidence=confidence, basis=basis,
            verdict=verdict, reasoning=reasoning)
    except Exception as exc:  # noqa: BLE001 — плохие данные => честный ноль
        return _failure(question, "tsetlin", str(exc))


def answer_from_data(question: str, payload: Any) -> Dict[str, Any]:
    """Разбор явного JSON data; никогда не создаёт данные самостоятельно."""
    if isinstance(payload, list):
        payload = {"observations": payload}
    if not isinstance(payload, dict) or not payload:
        return _failure(question, "data", "ожидается непустой JSON-объект data")
    # Допустим как {"data": {...}}, так и сам объект данных.
    if isinstance(payload.get("data"), dict) and not any(
            k in payload for k in ("observations", "examples", "x1", "features")):
        payload = payload["data"]
    kind = str(payload.get("kind") or payload.get("type") or "").lower()
    if not kind:
        kind = "tsetlin" if ("examples" in payload or "features" in payload
                             or "labels" in payload) else "gmdh"
    if kind in ("numeric", "number", "gmdh", "мгуа"):
        return _numeric_answer(question, payload)
    if kind in ("rule", "rules", "tsetlin", "цетлин"):
        return _rule_answer(question, payload)
    return _failure(question, kind or "data", f"неизвестный kind: {kind}")


# ── объяснение обычного ответа, без изменения его текста по умолчанию ──
def explain_reasoning(question: str, out: Dict[str, Any]) -> Dict[str, Any]:
    """Read-only трасса существующих механизмов для объяснительного режима.

    ДСМ и иммунитет не высаживают рёбра и не меняют ответ. Особенно важно:
    найденная аналогия остаётся пометкой гипотезы, а не становится фактом.
    """
    steps: List[Dict[str, Any]] = []
    kt, route = _knowledge(question)
    steps.append({"step": "knowledge_type", "module": "method_registry",
                  "ok": not bool(route.get("error")), "result": kt,
                  **({"error": route["error"]} if route.get("error") else {})})
    contract = out.get("contract") or {}
    steps.append({"step": "provenance", "module": "nature_bridge.contract",
                  "ok": bool(contract.get("provenance")),
                  "result": contract.get("provenance") or "нет источника"})
    verdict = (contract.get("verification") or {}).get("вердикт")
    if verdict:
        steps.append({"step": "verification", "module": "contract.verification",
                      "ok": True, "result": verdict})

    if kt == "refusal":
        try:
            try:
                from .nature_bridge import _refusal_findings
            except ImportError:  # pragma: no cover
                from nature_bridge import _refusal_findings
            findings = _refusal_findings(question)
            steps.append({"step": "contradiction_audit",
                          "module": "belief_immune.detect_contradiction(read-only)",
                          "ok": True, "result": findings})
        except Exception as exc:  # noqa: BLE001
            steps.append({"step": "contradiction_audit", "ok": False,
                          "error": str(exc)[:160]})
    elif str(out.get("status")) == "hypothesis":
        try:
            try:
                from .hypothesis_dsm import hypothesize
                from .living_graph import get_living_graph
            except ImportError:  # pragma: no cover
                from hypothesis_dsm import hypothesize
                from living_graph import get_living_graph
            hyp = hypothesize(get_living_graph(), question, plant=False)
            steps.append({"step": "dsm_analogy",
                          "module": "hypothesis_dsm.hypothesize(plant=false)",
                          "ok": True,
                          "result": {"status": hyp.get("status"),
                                     "phrase": hyp.get("phrase") or "",
                                     "analogues": hyp.get("analogue") or []},
                          "used_as_fact": False})
        except Exception as exc:  # noqa: BLE001
            steps.append({"step": "dsm_analogy", "ok": False,
                          "error": str(exc)[:160]})

    summary_parts = [f"Тип знания: {kt}.", f"Статус ответа: {out.get('status')}."]
    for step in steps:
        if step.get("step") == "dsm_analogy" and step.get("ok"):
            phrase = (step.get("result") or {}).get("phrase") or ""
            summary_parts.append(
                "ДСМ проверил аналогию read-only: "
                + (phrase or "подходящей аналогии нет") +
                "; она не засчитана как факт.")
        elif step.get("step") == "contradiction_audit" and step.get("ok"):
            summary_parts.append(
                f"Иммунитет read-only нашёл коллизий: {len(step.get('result') or [])}.")
    if contract.get("provenance"):
        summary_parts.append("Источник: " + str(contract["provenance"]))
    return {"knowledge_type": kt, "route": route, "steps": steps,
            "summary": " ".join(summary_parts)}
