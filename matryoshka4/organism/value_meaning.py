#!/usr/bin/env python3
"""value_meaning.py — минимальный пилот «значение → слот/роль → смысл».

Этот модуль НЕ утверждает, что в существующей Ромашке уже есть 300 000
персональных нейросетей. В текущей базе у ``Slot`` есть ``arch`` и ``blob``,
но нет ``value_id``; поэтому старый слот нельзя silently привязать к слову.

Пилот делает три разделённые вещи:

* общий детерминированный trunk строит рольовые признаки из точного
  словарного/УПК источника и value↔value связей;
* у каждого значения есть свой linear residual adapter. Он обучается только
  на примерах с подтверждённым провенансом и явными целевыми ролями;
* рольовые вклады укладываются в обычные ``PetalFrame`` Ромашки и
  агрегируются через существующий ``chamomile.aggregate``.

Source slot — это запись самого словаря/УПК, а не выдуманный физический
слот нейросети. Для подключения реального слота нужен отдельный
``bind_slot`` с подтверждённым proof. Без него остальные роли честно
воздерживаются. Рольовые cue-лексиконы — bootstrap эвристика, а не
утверждение о уже обученной семантике архитектур.

Никакой записи в рабочие living/consciousness/nano_models DB по умолчанию:
пилот в памяти; необязательный ``store_path`` создаёт отдельный JSON-файл.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np

try:  # package and flat modes used by the organism
    from .chamomile import (FLAG_ABSTAIN, ROLE_CODES, PetalFrame, aggregate)
except ImportError:  # pragma: no cover
    from chamomile import FLAG_ABSTAIN, ROLE_CODES, PetalFrame, aggregate


# Именно десять ролей существующего протокола Ромашки, а не выдуманная
# новая система ролей. Порядок важен: он становится порядком 10 измерений.
ROLE_NAMES: Tuple[str, ...] = tuple(ROLE_CODES.keys())
ROLE_INDEX = {name: i for i, name in enumerate(ROLE_NAMES)}
MAX_PILOT_VALUES = 1000

_TOKEN_RE = re.compile(r"[а-яёa-z0-9]+")


def _norm(value: Any) -> str:
    """Каноническое значение без потери дефисных акронимов в проверке."""
    return re.sub(r"\s+", " ", str(value or "").strip().lower().replace("ё", "е"))


def _tokens(value: Any) -> List[str]:
    # Дефис не даёт случайно совпасть «ng» с «ng-rc»: обе стороны
    # нормализуются одинаково, а phrase check требует всю последовательность.
    return _TOKEN_RE.findall(_norm(value).replace("-", " "))


def _contains_value(value: str, text: str) -> bool:
    wanted = _tokens(value)
    if not wanted:
        return False
    have = _tokens(text)
    n = len(wanted)
    return any(have[i:i + n] == wanted for i in range(len(have) - n + 1))


class ProvenanceError(ValueError):
    """Отказ обновления: proof неподтверждён или не относится к значению."""


@dataclass(frozen=True)
class SourceProof:
    """Подтверждённая опора значения, а не просто строка из ответа.

    ``exact_entry=True`` разрешено только загрузчику точной dictionary/UPK
    записи. Для произвольного caller text требуется, чтобы значение действительно
    присутствовало в тексте как целая фраза/термин.
    """

    value_id: str
    source_ref: str
    text: str
    kind: str
    confirmed: bool = False
    exact_entry: bool = False

    def validate(self) -> str:
        value = _norm(self.value_id)
        if not value or not self.source_ref or not str(self.text or "").strip():
            raise ProvenanceError("нужны value_id, source_ref и непустой текст")
        if not self.confirmed:
            raise ProvenanceError(f"провенанс не подтверждён: {self.source_ref}")
        if self.exact_entry and self.kind not in ("dictionary", "upk"):
            raise ProvenanceError("exact_entry разрешён только точному dictionary/UPK source")
        if not self.exact_entry and not _contains_value(value, self.text):
            raise ProvenanceError(
                f"источник {self.source_ref} не содержит точное значение «{value}»")
        return value

    @property
    def digest(self) -> str:
        raw = "\x1f".join((self.value_id, self.source_ref, self.kind,
                           self.text, str(self.confirmed), str(self.exact_entry)))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


@dataclass
class AdapterExample:
    """Один подтверждённый пример обучения пер-значения адаптера."""

    proof: SourceProof
    targets: Mapping[str, float] | Sequence[float]
    related: Sequence[Mapping[str, Any]] = field(default_factory=tuple)


@dataclass
class SlotBinding:
    value_id: str
    slot_id: str
    role: str
    proof: SourceProof
    node_id: Optional[str] = None
    weight: float = 1.0

    def as_dict(self) -> Dict[str, Any]:
        return {
            "value_id": self.value_id, "slot_id": self.slot_id,
            "node_id": self.node_id, "role": self.role,
            "weight": round(float(self.weight), 4),
            "source_ref": self.proof.source_ref,
            "proof_sha256": self.proof.digest,
        }


@dataclass
class ValueAdapter:
    """Общий trunk + индивидуальный linear residual для одного значения."""

    value_id: str
    source_text: str = ""
    source_refs: List[str] = field(default_factory=list)
    related: List[Dict[str, Any]] = field(default_factory=list)
    # shape (n_features, 10); zero matrix означает bootstrap без обучения.
    weights: List[List[float]] = field(default_factory=list)
    trained: bool = False
    revision: int = 0

    def as_dict(self) -> Dict[str, Any]:
        return {
            "value_id": self.value_id, "trained": self.trained,
            "revision": self.revision, "source_refs": list(self.source_refs),
            "related": list(self.related),
        }


# Рольовые cue — явно пилотная эвристика. Она нужна для воспроизводимого
# bootstrap, а не для утверждения, что HDC/CfC/etc. «понимают» эти слова.
ROLE_CUES: Dict[str, Tuple[str, ...]] = {
    "hdc": ("образ", "смысл", "связь", "координат", "гипервектор", "семант"),
    "cfc": ("время", "динамик", "процесс", "измен", "непрерыв"),
    "tsetlin": ("правил", "услови", "клауз", "вывод", "решени"),
    "mgu": ("формул", "модел", "регресс", "зависим", "вычисл"),
    "lut_kan": ("структур", "функц", "узл", "слой", "инвариант"),
    "wisard": ("бинар", "признак", "маск", "клауз", "дерев"),
    "snn": ("событи", "импульс", "спайк", "нейрон", "сигнал"),
    "esn": ("последователь", "состояни", "резервуар", "память", "такт"),
    "gmdh": ("формул", "полином", "оптим", "модел", "прогноз"),
    "generic": ("словар", "определ", "поняти", "термин", "текст"),
}
RELATION_NAMES: Tuple[str, ...] = (
    "hypernym", "hyponym", "synonym", "association", "upk", "other",
)
FEATURE_NAMES: Tuple[str, ...] = ROLE_NAMES + RELATION_NAMES + ("bias",)


def _relation_name(relation: Any) -> str:
    rel = _norm(relation).replace(" ", "_")
    if rel in ("hypernym", "гипероним", "hypernymy"):
        return "hypernym"
    if rel in ("hyponym", "гипоним", "hyponymy"):
        return "hyponym"
    if rel in ("synonym", "synonyms", "синоним", "синонимия"):
        return "synonym"
    if rel in ("association", "assoc", "ассоциация", "ассоциативное"):
        return "association"
    if rel in ("upk", "layer", "слой"):
        return "upk"
    return "other"


class SharedSemanticTrunk:
    """Общий детерминированный признаковый trunk для всех значений.

    Первые 10 компонентов — рольовые cue, следующие 6 — типы value↔value
    связей, последний — bias для linear residual. Никаких случайных весов:
    один и тот же source даёт один и тот же результат.
    """

    def _cue_vector(self, value: str, text: str,
                    related: Sequence[Mapping[str, Any]]) -> List[float]:
        hay = _norm(" ".join([value, text] + [
            str(x.get("value") or x.get("to") or x.get("lemma") or "")
            for x in related]))
        out: List[float] = []
        for role in ROLE_NAMES:
            hits = sum(1 for cue in ROLE_CUES[role] if cue in hay)
            # один cue — слабый сигнал, два и более — сильнее; не нормируем
            # по сумме, чтобы отсутствие роли не создавало фиктивный консенсус.
            out.append(min(1.0, hits / 2.0))
        # generic получает небольшую опору длины источника даже когда ни один
        # специализированный cue не сработал. Это диагностика source-only, не
        # утверждение о работе девяти остальных архитектур.
        if not any(out[:-1]):
            out[-1] = max(out[-1], min(1.0, len(_tokens(text)) / 30.0))
        return out

    def base_roles(self, value: str, text: str = "",
                   related: Sequence[Mapping[str, Any]] = ()) -> List[float]:
        return self._cue_vector(value, text, related)

    def features(self, value: str, text: str = "",
                 related: Sequence[Mapping[str, Any]] = ()) -> List[float]:
        base = self._cue_vector(value, text, related)
        counts = {name: 0 for name in RELATION_NAMES}
        for item in related:
            counts[_relation_name(item.get("relation") or item.get("type"))] += 1
        relations = [min(1.0, counts[name] / 2.0) for name in RELATION_NAMES]
        return base + relations + [1.0]


@dataclass
class _PilotReport:
    values: int
    dictionary: int
    upk: int
    links: int
    bindings: int
    trained: int
    limit: int
    frequency_source: str


class ValueMeaningPilot:
    """In-memory pilot с явным гейтом провенанса и необязательным JSON store.

    ``available_slots`` и ``lattice_nodes`` — опциональные реестры для проверки
    ссылок. Если они не заданы, bind_slot допускает pilot ID, но помечает их
    как ``pilot``; это не создаёт иллюзии существующего физического слота.
    """

    def __init__(self, trunk: Optional[SharedSemanticTrunk] = None,
                 available_slots: Optional[Iterable[str]] = None,
                 lattice_nodes: Optional[Iterable[str]] = None,
                 store_path: Optional[str] = None):
        self.trunk = trunk or SharedSemanticTrunk()
        self.available_slots = (set(available_slots)
                                if available_slots is not None else None)
        self.lattice_nodes = (set(lattice_nodes)
                              if lattice_nodes is not None else None)
        self.store_path = Path(store_path) if store_path else None
        self.adapters: Dict[str, ValueAdapter] = {}
        self.bindings: Dict[str, List[SlotBinding]] = {}
        self.value_links: Dict[str, List[Dict[str, Any]]] = {}
        self._lock = threading.RLock()
        self._last_report: Dict[str, Any] = {}
        if self.store_path and self.store_path.exists():
            self._load_store()

    # ── загрузка и bootstrap ───────────────────────────────────────────
    def ensure_source(self, value: str, text: str, ref: str, kind: str,
                      related: Optional[Sequence[Mapping[str, Any]]] = None,
                      node_id: Optional[str] = None) -> ValueAdapter:
        """Добавить точную запись вне первоначальных 1000 candidate values."""
        if kind not in ("dictionary", "upk"):
            raise ValueError("ensure_source accepts exact dictionary/upk records only")
        value = _norm(value)
        with self._lock:
            if value not in self.adapters and len(self.adapters) >= MAX_PILOT_VALUES:
                # Не раздуваем пилот при запросе термина вне начальной выборки.
                # Удаляем только не обученный source-only candidate; trained
                # adapter и явно подтверждённые physical bindings не трогаем.
                candidates = [
                    key for key, adapter in self.adapters.items()
                    if not adapter.trained
                    and len(self.bindings.get(key, [])) == 1
                    and self.bindings[key][0].slot_id.startswith("source:")
                ]
                if not candidates:
                    raise ValueError("пилот заполнен trained/physical adapter'ами")
                victim = candidates[-1]
                del self.adapters[victim]
                del self.bindings[victim]
                self.value_links.pop(victim, None)
                for key in list(self.value_links):
                    self.value_links[key] = [
                        item for item in self.value_links[key]
                        if item.get("value") != victim]
            result = self._add_source(value, text, ref, kind, related, node_id)
            self._save_store()
            return result

    def _add_source(self, value: str, text: str, ref: str, kind: str,
                    related: Optional[Sequence[Mapping[str, Any]]] = None,
                    node_id: Optional[str] = None) -> ValueAdapter:
        value = _norm(value)
        if not value or not str(text or "").strip():
            raise ValueError("source нужен с непустым значением и текстом")
        proof = SourceProof(value, ref, str(text), kind,
                            confirmed=True, exact_entry=True)
        proof.validate()
        with self._lock:
            adapter = self.adapters.get(value)
            if adapter is None:
                adapter = ValueAdapter(value_id=value, source_text=str(text),
                                       source_refs=[ref])
                self.adapters[value] = adapter
            elif ref not in adapter.source_refs:
                adapter.source_refs.append(ref)
            if related:
                adapter.related = [dict(x) for x in related]
            slot_id = f"source:{kind}:{ref}"
            existing = self.bindings.setdefault(value, [])
            if not any(b.slot_id == slot_id for b in existing):
                existing.append(SlotBinding(
                    value_id=value, slot_id=slot_id, role="generic",
                    proof=proof, node_id=node_id, weight=1.0))
            return adapter

    @staticmethod
    def _dictionary_items(dictionary: Any) -> List[Tuple[str, str, str]]:
        if isinstance(dictionary, Mapping):
            items = []
            for lemma, record in dictionary.items():
                if isinstance(record, Mapping):
                    definition = str(record.get("definition") or "")
                    sources = str(record.get("sources") or "dictionary")
                else:
                    definition, sources = str(record or ""), "dictionary"
                items.append((str(lemma), definition, sources))
            return items
        items = []
        for record in dictionary or []:
            if isinstance(record, Mapping):
                items.append((str(record.get("lemma") or record.get("value") or ""),
                              str(record.get("definition") or record.get("text") or ""),
                              str(record.get("sources") or "dictionary")))
            else:
                items.append((str(record[0]), str(record[1]),
                              str(record[2]) if len(record) > 2 else "dictionary"))
        return items

    def bootstrap(self, dictionary: Any = None, upk: Optional[Iterable[Mapping[str, Any]]] = None,
                  links: Optional[Iterable[Sequence[Any]]] = None,
                  limit: int = MAX_PILOT_VALUES,
                  frequencies: Optional[Mapping[str, float]] = None,
                  rwn_path: Optional[str] = None,
                  frequency_source: Optional[str] = None) -> Dict[str, Any]:
        """Bootstrap точных источников, не обучая адаптеры наслепую.

        ``frequencies`` необязательна: в merged_dictionary.csv её нет. Если
        её не передать, выбор детерминированный по лемме и отчёт прямо
        говорит ``frequency_source=not-available``; не выдумываем «частотные»
        1000 значений. Верхняя граница пилота — 1000 значений.
        """
        if not 1 <= int(limit) <= MAX_PILOT_VALUES:
            raise ValueError(f"пилот ограничен {MAX_PILOT_VALUES} значениями")
        limit = int(limit)
        frequencies = frequencies or {}
        dict_items = self._dictionary_items(dictionary)
        # UPK имеет приоритет как отдельный источник, затем точные dictionary
        # статьи. Не берём partial component matches.
        upk_items: List[Tuple[str, str, str]] = []
        id_to_value: Dict[str, str] = {}
        for record in upk or []:
            word = str(record.get("word_ru") or record.get("lemma") or "")
            word_id = str(record.get("word_id") or word)
            if not word:
                continue
            text_parts = [str(record.get(k) or "") for k in (
                "definition", "layer2_name", "layer3_meaning",
                "layer4_context_name")]
            text = " ".join(x for x in text_parts if x) or word
            upk_items.append((word, text, f"upk:{word_id}"))
            id_to_value[word_id] = _norm(word)
            id_to_value[_norm(word)] = _norm(word)

        def dict_key(item: Tuple[str, str, str]) -> Tuple[float, str]:
            lemma = _norm(item[0])
            return (-float(frequencies.get(lemma, frequencies.get(item[0], 0.0))),
                    lemma)

        # Сначала UPK, затем dictionary; общий лимит не даёт незаметно
        # раздуть пилот до 300k adapter'ов.
        selected: List[Tuple[str, str, str, str]] = []
        for word, text, ref in upk_items:
            selected.append((_norm(word), text, ref, "upk"))
        for lemma, definition, sources in sorted(dict_items, key=dict_key):
            selected.append((_norm(lemma), definition,
                             f"dictionary:{sources}:{_norm(lemma)}", "dictionary"))
        seen: set = set(self.adapters)
        n_dict = n_upk = 0
        for value, text, ref, kind in selected:
            if not value or value in seen or not str(text or "").strip():
                continue
            if len(seen) >= limit:
                break
            self._add_source(value, text, ref, kind)
            seen.add(value)
            n_dict += int(kind == "dictionary")
            n_upk += int(kind == "upk")

        # value↔value: UPK links могут использовать word_id вместо word_ru.
        n_links = 0
        for link in links or []:
            if len(link) < 2:
                continue
            a = id_to_value.get(str(link[0]), _norm(link[0]))
            b = id_to_value.get(str(link[1]), _norm(link[1]))
            if a not in self.adapters or b not in self.adapters or a == b:
                continue
            relation = str(link[2]) if len(link) > 2 else "association"
            weight = float(link[3]) if len(link) > 3 and link[3] is not None else 1.0
            item = {"value": b, "relation": relation,
                    "weight": weight, "source_ref": f"upk-link:{a}:{b}"}
            self.value_links.setdefault(a, []).append(item)
            self.adapters[a].related = list(self.value_links[a])
            n_links += 1

        if rwn_path:
            n_links += self._bootstrap_rwn(Path(rwn_path), seen)

        self._last_report = {
            "values": len(self.adapters), "dictionary": n_dict, "upk": n_upk,
            "links": n_links, "bindings": sum(map(len, self.bindings.values())),
            "trained": sum(a.trained for a in self.adapters.values()),
            "limit": limit,
            "frequency_source": (frequency_source or
                                 ("provided" if frequencies else "not-available")),
            "model": "shared-trunk+linear-residual-pilot",
            "note": "bootstrap не обучает адаптеры; source slot не является физическим слотом Ромашки",
        }
        self._save_store()
        return dict(self._last_report)

    def _bootstrap_rwn(self, path: Path, selected: set) -> int:
        """Добавить реальные RuWordNet связи между уже bootstrap значениями."""
        if path.is_file():
            graph_path = (path if path.name == "rwn_graph.json"
                          else path.parent / "rwn_graph.json")
            links_path = (path if path.name == "rwn_links.json"
                          else path.parent / "rwn_links.json")
        else:
            graph_path = path / "rwn_graph.json"
            links_path = path / "rwn_links.json"
        if not graph_path.is_file() or not links_path.is_file():
            return 0
        try:
            graph = json.loads(graph_path.read_text(encoding="utf-8"))
            rwn_links = json.loads(links_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return 0
        syn_to_lemmas: Dict[str, List[str]] = {}
        for lemma, synsets in rwn_links.items():
            norm = _norm(lemma)
            if norm not in selected:
                continue
            for sid in synsets:
                syn_to_lemmas.setdefault(str(sid), []).append(norm)
        added = 0
        for child, relation, parent in graph.get("edges", []):
            if relation not in ("hypernym", "hyponym"):
                continue
            for a in syn_to_lemmas.get(str(child), []):
                for b in syn_to_lemmas.get(str(parent), []):
                    if a == b or a not in selected or b not in selected:
                        continue
                    item = {"value": b, "relation": relation, "weight": 1.0,
                            "source_ref": f"rwn:{child}:{relation}:{parent}"}
                    bucket = self.value_links.setdefault(a, [])
                    if item not in bucket:
                        bucket.append(item)
                        added += 1
                    self.adapters[a].related = list(bucket)
        # Синонимия по общему synset — отдельный тип value↔value связи.
        for lemmas in syn_to_lemmas.values():
            for a in lemmas:
                for b in lemmas:
                    if a == b:
                        continue
                    item = {"value": b, "relation": "synonym", "weight": 1.0,
                            "source_ref": "rwn:synset"}
                    bucket = self.value_links.setdefault(a, [])
                    if item not in bucket:
                        bucket.append(item)
                        added += 1
                    self.adapters[a].related = list(bucket)
        return added

    # ── подтверждённый binding и обучение ──────────────────────────────
    def bind_slot(self, value: str, slot_id: str, role: str,
                  proof: SourceProof, node_id: Optional[str] = None,
                  weight: float = 1.0) -> Dict[str, Any]:
        """Подключить реальный/pilot slot только после proof.validate()."""
        value = _norm(value)
        if value != proof.validate():
            raise ProvenanceError("proof относится к другому значению")
        if role not in ROLE_INDEX:
            raise ValueError(f"неизвестная роль {role}; ожидаются {ROLE_NAMES}")
        if not str(slot_id or "").strip():
            raise ValueError("нужен slot_id")
        if self.available_slots is not None and slot_id not in self.available_slots:
            raise ValueError(f"слот {slot_id} отсутствует в реестре")
        if node_id and self.lattice_nodes is not None and node_id not in self.lattice_nodes:
            raise ValueError(f"узел coord_lattice {node_id} отсутствует")
        weight = float(weight)
        if not math.isfinite(weight) or not 0.0 < weight <= 1.0:
            raise ValueError("weight должен быть в (0, 1]")
        if value not in self.adapters:
            # Binding не создаёт адаптер из воздуха: нужен bootstrap source.
            raise ProvenanceError("сначала bootstrap точного source значения")
        binding = SlotBinding(value, slot_id, role, proof, node_id, weight)
        with self._lock:
            bucket = self.bindings.setdefault(value, [])
            bucket[:] = [b for b in bucket if b.slot_id != slot_id]
            bucket.append(binding)
        self._save_store()
        return binding.as_dict()

    @staticmethod
    def _target_vector(targets: Mapping[str, float] | Sequence[float]) -> List[float]:
        if isinstance(targets, Mapping):
            unknown = set(targets) - set(ROLE_NAMES)
            if unknown:
                raise ValueError(f"неизвестные целевые роли: {sorted(unknown)}")
            values = [float(targets.get(role, 0.0)) for role in ROLE_NAMES]
        else:
            values = [float(x) for x in targets]
            if len(values) != len(ROLE_NAMES):
                raise ValueError(f"нужно ровно {len(ROLE_NAMES)} целевых значений")
        if not values or any(not math.isfinite(x) or not -1.0 <= x <= 1.0 for x in values):
            raise ValueError("цели ролей должны быть конечными числами в [-1, 1]")
        return values

    def fit_adapter(self, value: str,
                    examples: Sequence[AdapterExample], ridge: float = 0.5
                    ) -> Dict[str, Any]:
        """Обучить individual residual строго после проверки всех examples.

        Это линейный adapter, а не заявление о обученной большой нейросети.
        Если хотя бы один proof/target невалиден, старый adapter не меняется.
        """
        value = _norm(value)
        if value not in self.adapters:
            raise ProvenanceError("нет bootstrap adapter для значения")
        if not examples:
            raise ValueError("нужен хотя бы один подтверждённый example")
        if not math.isfinite(float(ridge)) or float(ridge) <= 0:
            raise ValueError("ridge должен быть положительным")
        # Сначала все проверки: никакой частичной мутации при ошибке.
        for example in examples:
            if example.proof.validate() != value:
                raise ProvenanceError("example proof относится к другому значению")
            self._target_vector(example.targets)
        x = np.asarray([
            self.trunk.features(value, ex.proof.text, ex.related)
            for ex in examples], dtype=np.float64)
        base = np.asarray([
            self.trunk.base_roles(value, ex.proof.text, ex.related)
            for ex in examples], dtype=np.float64)
        y = np.asarray([self._target_vector(ex.targets) for ex in examples],
                       dtype=np.float64) - base
        # Ridge-решение без external ML dependencies. Bias уже есть в x.
        gram = x.T @ x + float(ridge) * np.eye(x.shape[1])
        weights = np.linalg.solve(gram, x.T @ y)
        adapter = self.adapters[value]
        # Атомарная замена только после успешного solve.
        adapter.weights = weights.tolist()
        adapter.trained = True
        adapter.revision += 1
        adapter.source_text = examples[-1].proof.text
        for ex in examples:
            if ex.proof.source_ref not in adapter.source_refs:
                adapter.source_refs.append(ex.proof.source_ref)
            if ex.related:
                adapter.related = [dict(r) for r in ex.related]
        self._save_store()
        return adapter.as_dict()

    # ── вклад в смысл и агрегация 10 ролей ─────────────────────────────
    def contribute(self, value: str,
                   text: Optional[str] = None,
                   related: Optional[Sequence[Mapping[str, Any]]] = None
                   ) -> Dict[str, Any]:
        value = _norm(value)
        adapter = self.adapters.get(value)
        if adapter is None:
            return {
                "status": "unknown", "value": value,
                "roles": {role: 0.0 for role in ROLE_NAMES},
                "slot_bindings": [], "aggregation": aggregate([]),
                "provenance": [], "model": "shared-trunk+linear-residual-pilot",
            }
        source_text = adapter.source_text if text is None else str(text or "")
        related = adapter.related if related is None else list(related)
        base = self.trunk.base_roles(value, source_text, related)
        if adapter.trained and adapter.weights:
            x = np.asarray(self.trunk.features(value, source_text, related),
                           dtype=np.float64)
            w = np.asarray(adapter.weights, dtype=np.float64)
            residual = x @ w
        else:
            residual = np.zeros(len(ROLE_NAMES), dtype=np.float64)
        raw = np.clip(np.asarray(base) + residual, -1.0, 1.0)
        bindings = list(self.bindings.get(value, []))
        frames: List[PetalFrame] = []
        for i, role in enumerate(ROLE_NAMES):
            matching = [b for b in bindings if b.role == role]
            if not matching:
                frames.append(PetalFrame(role=ROLE_CODES[role], confidence=0,
                                         flags=FLAG_ABSTAIN, values=[0] * 12))
                continue
            # Каждый role slot голосует только за свою размерность. Так
            # aggregate не смешивает 10 разных смыслов в одно случайное число.
            values = [0] * 12
            values[i] = int(round(float(raw[i]) * 100))
            confidence = max(1, min(127, int(round(
                100 * max(float(b.weight) for b in matching)))))
            frames.append(PetalFrame(role=ROLE_CODES[role],
                                     confidence=confidence, values=values))
        aggregation = aggregate(frames)
        result = {
            "status": "trained" if adapter.trained else "bootstrap",
            "value": value, "model": "shared-trunk+linear-residual-pilot",
            "roles": {role: round(float(raw[i]), 4)
                      for i, role in enumerate(ROLE_NAMES)},
            "trunk": {role: round(float(base[i]), 4)
                      for i, role in enumerate(ROLE_NAMES)},
            "adapter": adapter.as_dict(),
            "slot_bindings": [b.as_dict() for b in bindings],
            "aggregation": aggregation,
            "provenance": sorted(set(adapter.source_refs)),
            "caution": ("рольовые cue — bootstrap эвристика; обученный linear "
                        "adapter не является независимым подтверждением факта"),
        }
        return result

    # ── необязательный отдельный JSON store ────────────────────────────
    def _save_store(self) -> None:
        if not self.store_path:
            return
        payload = {
            "version": 1,
            "adapters": {k: {**v.as_dict(), "source_text": v.source_text,
                             "weights": v.weights} for k, v in self.adapters.items()},
            "bindings": {k: [b.as_dict() for b in v]
                         for k, v in self.bindings.items()},
            "value_links": self.value_links,
        }
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.store_path.with_suffix(self.store_path.suffix + ".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.store_path)

    def _load_store(self) -> None:
        if not self.store_path:
            return
        try:
            payload = json.loads(self.store_path.read_text(encoding="utf-8"))
            for key, record in (payload.get("adapters") or {}).items():
                self.adapters[_norm(key)] = ValueAdapter(
                    value_id=_norm(key), source_text=record.get("source_text", ""),
                    source_refs=list(record.get("source_refs") or []),
                    related=list(record.get("related") or []),
                    weights=record.get("weights") or [],
                    trained=bool(record.get("trained")),
                    revision=int(record.get("revision") or 0))
            # Store не восстанавливает SourceProof молча: bindings нужно
            # подтверждать заново. Это намеренный gate при перезагрузке.
            self.value_links = payload.get("value_links") or {}
        except (OSError, ValueError, TypeError):
            self.adapters = {}
            self.value_links = {}

    def report(self) -> Dict[str, Any]:
        return {
            "values": len(self.adapters),
            "trained_adapters": sum(a.trained for a in self.adapters.values()),
            "bindings": sum(len(v) for v in self.bindings.values()),
            "value_links": sum(len(v) for v in self.value_links.values()),
            "roles": list(ROLE_NAMES),
            "last_bootstrap": dict(self._last_report),
        }


def load_upk_sources(db_path: str) -> Tuple[List[Dict[str, Any]], List[List[Any]]]:
    """Прочитать UPK/links по временной копии, без singleton-записи.

    ``cozo_shvedova_lexicon`` при импорте создаёт синглтон и заполняет DB;
    для read-only pilot этого импорта избегаем. Копия небольшая и живёт только
    внутри функции. Если файл/драйвер недоступен — честно возвращаем пусто.
    """
    path = Path(db_path)
    if not path.is_file():
        return [], []
    try:
        import shutil
        import tempfile
        import pycozo
        with tempfile.TemporaryDirectory(prefix="m4-upk-read-") as tmp:
            snapshot = Path(tmp) / path.name
            shutil.copy2(path, snapshot)
            client = pycozo.Client("sqlite", str(snapshot), dataframe=False)
            try:
                fields = ("word_id", "word_ru", "definition", "layer2_name",
                          "layer3_meaning", "layer4_context_name")
                rows = client.run(
                    "?[word_id, word_ru, definition, layer2_name, "
                    "layer3_meaning, layer4_context_name] := "
                    "*upk_lexicon{word_id, word_ru, definition, layer2_name, "
                    "layer3_meaning, layer4_context_name}")["rows"]
                records = [dict(zip(fields, row)) for row in rows]
                links = client.run(
                    "?[from_word, to_word, relation_type, weight, meaning] := "
                    "*semantic_concept_link{from_word, to_word, relation_type, "
                    "weight, meaning}")["rows"]
                return records, [list(row) for row in links]
            finally:
                close = getattr(client, "close", None)
                if close:
                    close()
    except Exception:  # noqa: BLE001 — optional source must not break answers
        return [], []


def pilot_from_dictionary(dictionary: Any, limit: int = MAX_PILOT_VALUES,
                          rwn_path: Optional[str] = None,
                          frequencies: Optional[Mapping[str, float]] = None
                          ) -> ValueMeaningPilot:
    """Удобный entry point для battery/probe без записи в рабочую БД."""
    pilot = ValueMeaningPilot()
    pilot.bootstrap(dictionary=dictionary, limit=limit,
                    frequencies=frequencies, rwn_path=rwn_path)
    return pilot


if __name__ == "__main__":  # небольшой локальный smoke report
    import csv
    base = Path(__file__).resolve().parent.parent / "data" / "dict" / "hdc"
    table: Dict[str, Dict[str, str]] = {}
    with (base / "merged_dictionary.csv").open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            if row.get("lemma") and row.get("definitions"):
                table[row["lemma"]] = {
                    "definition": row["definitions"].split(" ||| ")[0],
                    "sources": row.get("sources") or "dictionary",
                }
    p = pilot_from_dictionary(table, rwn_path=str(base))
    print(json.dumps(p.report(), ensure_ascii=False, indent=2))
    for word in ("дружба", "ненасилие", "бытие", "время"):
        if word in p.adapters:
            print(word, json.dumps(p.contribute(word), ensure_ascii=False))
