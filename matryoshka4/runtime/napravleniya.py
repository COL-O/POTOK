# -*- coding: utf-8 -*-
"""Осмысленность по всем направлениям (слово 27.12, №161).

«Смотри и создавай осмысленые ответы, по всем направлениям» — значит
мерить не одну ветку моста, а матрицу: **пять чатов организма × восемь
типов знания**. Тип знания — тот же, что считает `method_registry`
(№154/160), чаты — те же пять, что сверяет Полёт.3.

Классы ответа:
  content  — есть существо (не эхо вопроса, не вода);
  zero     — честный отказ («в корпусе нет») — правильный ответ там, где
             материала действительно нет;
  reading  — показание приборов (часы/инвентарь/счёт) — там, где корпус и
             не нужен;
  echo     — только эхо вопроса / шаблон без содержания — ПРОВАЛ;
  water    — много букв, но нет ни одной содержательной леммы вопроса
             (самостатус вместо ответа: «организм в биогармонии…») — ПРОВАЛ;
  empty    — пусто или чат не ответил — ПРОВАЛ.

    python3 matryoshka4/runtime/napravleniya.py            # матрица
    python3 matryoshka4/runtime/napravleniya.py --strict   # код != 0 при провале
"""
from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT = Path(__file__).resolve().parent.parent.parent
for _p in (str(ROOT), str(ROOT / "matryoshka4"),
           str(ROOT / "matryoshka4" / "organism")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

BASE = "http://127.0.0.1:8003"
CHATS: List[Tuple[str, str, str]] = [
    # имя, путь, имя поля с вопросом
    ("nano", "/api/nano/chat", "message"),
    ("daisy", "/api/nano/chat/daisy", "message"),
    ("cortex", "/api/organism/cortex/ask", "question"),
    ("self-help", "/api/self-help/assistant/ask", "text"),
    ("allies", "/api/v1/allies/chat", "question"),
]

# вопрос → (тип знания, ожидаемый класс: answer|zero|reading)
MATRIX: List[Tuple[str, str, str]] = [
    ("definition", "Что такое матрёшка в проекте?", "answer"),
    ("definition", "Что такое ненасилие?", "answer"),
    ("fact", "Почему Ганди поехал в Африку вместо Индии?", "answer"),
    ("fact", "Кто такой Махатма Ганди?", "answer"),
    ("relation", "Как связаны любовь и правда в учении Ганди?", "answer"),
    ("relation", "Как связаны труд и капитал?", "zero"),
    ("procedure", "Как устроена сборка ответа?", "answer"),
    ("procedure", "Как работает кворум пчёл?", "answer"),
    ("comparison", "Чем HNSW отличается от обычного индекса?", "zero"),
    # «пассивность» нет ни в корпусе, ни в словаре: честный ноль,
    # а не односторонняя цитата про ненасилие.
    ("comparison", "Чем ненасилие отличается от пассивности?", "zero"),
    ("time", "Когда Ганди вернулся в Индию?", "zero"),
    ("time", "Во сколько открыто?", "zero"),
    ("clock", "Который час?", "reading"),
    ("clock", "Какое сегодня число?", "reading"),
    ("refusal", "Есть ли противоречие в источниках про Ганди?", "zero"),
    ("refusal", "Что сомнительного в данных о рое?", "zero"),
]

ZERO_MARKS = ("честный", "нет в корпусе", "в корпусе нет", "статус 0",
              "не подтвержд", "материала нет", "нет данных", "не знаю",
              "не нашёл", "не найдено", "в базе пока нет", "нет ответа",
              "не подменяю", "не умею", "пока не", "ждём книгу",
              "загрузите книгу", "не уверен")
ECHO_ONLY = ("ваш вопрос", "уточните", "наберите помощь", "я — чат",
             "ассистент отделения", "мы, 4 800 000", "организм находится")
ZERO_MARKS = ZERO_MARKS + ("не уверены", "уточните вопрос", "ромашки молчат")


def _post(url: str, payload: Dict[str, Any],
          timeout: float = 45.0) -> Dict[str, Any]:
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def _text(d: Dict[str, Any]) -> str:
    for k in ("answer", "allies_verbal_response", "reply", "text",
              "response", "message"):
        v = d.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def _topical(q: str, a: str) -> bool:
    """Есть ли в ответе содержательные леммы вопроса (не «много букв»).

    Используем ту же нормализацию и полный список лемм, что и склейка
    ответов: иначе замер и реальный ответ спорят друг с другом.
    """
    try:
        from organism.nature_bridge import topic_covered
        return topic_covered(q, a)
    except Exception:  # noqa: BLE001
        ql = {w.strip("?.,!«»").replace("ё", "е")
              for w in q.lower().split()} - _STOP_Q
        al = {w.strip("?.,!«»").replace("ё", "е")
              for w in a.lower().split()}
    if not ql:
        return True
    return bool(ql & al)


_STOP_Q = {"что", "как", "почему", "кто", "где", "когда", "чем", "ли", "это",
           "таком", "такая", "такие", "такой", "много", "много", "во", "на",
           "в", "и", "или", "же", "ли", "мой", "мне", "the", "a", "is", "of"}

def classify(q: str, ans: str, out: Dict[str, Any] | None = None) -> str:
    """Класс ответа без обмана длиной и шапкой голоса.

    ``out`` — необязательный payload сборки: контракт помогает отличить
    честный ноль/показание от длинного текста. Два аргумента остаются
    совместимы с прежними вызовами и проверками.
    """
    a = (ans or "").strip()
    low = a.lower()
    if not a:
        return "empty"
    try:
        from organism.answer_grounding import classify_text
        shared = classify_text(q, a, out)
    except Exception:  # noqa: BLE001
        shared = "water"
    if shared in ("zero", "reading"):
        return shared
    out_status = str(((out or {}).get("contract") or {}).get("status") or
                     (out or {}).get("status") or "")
    if out_status == "hypothesis":
        return "zero"
    if shared == "content":
        return "content"
    body = re.sub(r"^ваш вопрос[:\s]*«?.*?»?\.?", "", low).strip()
    if len(body) < 25:
        return "echo"
    refused = any(m in low for m in ZERO_MARKS)
    if refused:
        return "zero"
    if any(low.startswith(e) for e in ECHO_ONLY) and len(a) < 200:
        return "echo"
    if len(a) >= 60:
        # Главное: ответ обязан быть ПРО ЭТО. Длинный самостатус — вода.
        if not _topical(q, a):
            return "water"
        return "content"
    return "echo"


def _strong_topic(q: str, ans: str) -> bool:
    """Для zero-вопроса нужно покрытие всех конкретных понятий."""
    try:
        from organism.nature_bridge import topic_covered
        return topic_covered(q, ans, all_required=True)
    except Exception:  # noqa: BLE001
        return _topical(q, ans)


def _time_evidence(q: str, ans: str, out: Dict[str, Any] | None) -> bool:
    """Дата/время должны быть в тексте ответа, не в названии книги."""
    texts: List[str] = []
    if out:
        texts.extend(str(f.get("text") or "") for f in
                     (out.get("facts") or []) if isinstance(f, dict))
        quote = out.get("quote") or {}
        if isinstance(quote, dict):
            texts.append(str(quote.get("text") or ""))
    if not texts:
        texts = [str(ans or "")]
    else:
        # Не даём году в названии источника выдать себя за дату события.
        texts.append("\n".join(ln for ln in str(ans or "").splitlines()
                               if not ln.strip().startswith("— «")))
    evidence = "\n".join(texts)
    return bool(re.search(
        r"(?<!\d)(?:1\d{3}|2\d{3})(?!\d)|\b\d{1,2}[.:]\d{2}\b|"
        r"\b\d{1,2}\.\d{2}\b|\b\d{1,2}\.\d{1,2}\.\d{2,4}\b|"
        r"января|февраля|марта|апреля|мая|июня|июля|августа|"
        r"сентября|октября|ноября|декабря", evidence, re.I))


def evaluate(expect: str, cls: str, q: str, ans: str,
             out: Dict[str, Any] | None = None) -> Tuple[str, str]:
    """(ok|bad, почему) — по существу, а не по объёму текста."""
    low = (ans or "").lower()
    if cls == "water":
        return "bad", "самостатус вместо ответа (нет лемм вопроса)"
    if expect == "reading":
        digits = sum(ch.isdigit() for ch in (ans or ""))
        if cls != "reading" or digits < 2:
            return "bad", f"показание нет ({cls})"
        if "ганди" in low or "цитата" in low:
            return "bad", "показание подменено цитатой"
        return "ok", "показание приборов"
    if cls == "empty":
        return "bad", "пустой ответ"
    if cls == "echo":
        return "bad", "эхо/вода без содержания"
    if expect == "answer":
        if cls == "zero":
            return "bad", "корпус это знает, а организм отказался"
        if cls != "content":
            return "bad", f"нет содержательного ответа ({cls})"
        return "ok", "есть существо"
    # may-refuse: честный ноль устроит, выдуманное или частичное — нет.
    if cls == "zero":
        return "ok", "честный ноль"
    if cls != "content":
        return "bad", f"нет ответа и честного нуля ({cls})"
    try:
        from organism.method_registry import knowledge_type
        kt = knowledge_type(q)
    except Exception:  # noqa: BLE001
        kt = ""
    if kt == "time" and not _time_evidence(q, ans, out):
        return "bad", "вопрос про время, а даты/времени в ответе нет"
    if kt in ("relation", "comparison", "refusal") and not _strong_topic(q, ans):
        return "bad", "текст частично по теме, но не отвечает на суть вопроса"
    return "ok", "есть существо"


def main() -> int:
    try:
        from organism import method_registry as mr
    except Exception:  # noqa: BLE001
        mr = None
    rows: List[Dict[str, Any]] = []
    for name, path, field in CHATS:
        for kt, q, expect in MATRIX:
            rec = {"chat": name, "kt": kt, "q": q, "expect": expect}
            try:
                d = _post(BASE + path, {field: q})
                ans = _text(d)
                rec["status"] = d.get("status") or ""
                rec["kt_said"] = d.get("knowledge_type") or ""
                rec["contract"] = bool(d.get("contract"))
                rec["len"] = len(ans)
                cls = classify(q, ans, d)
                rec["cls"] = cls
                ok, why = evaluate(expect, cls, q, ans, d)
                rec["ok"], rec["why"] = ok, why
                rec["head"] = ans[:90].replace("\n", " ")
            except urllib.error.HTTPError as e:
                rec.update(cls="empty", ok="bad",
                           why=f"HTTP {e.code}", head="", len=0,
                           status="", kt_said="", contract=False)
            except Exception as e:  # noqa: BLE001
                rec.update(cls="empty", ok="bad",
                           why=str(e)[:60], head="", len=0, status="",
                           kt_said="", contract=False)
            rows.append(rec)
            print(f"[{name:9}] {kt:10} {rec['cls']:7} {rec['ok']:3} "
                  f"{q[:44]:46} {rec['why'][:34]}  «{rec['head'][:44]}»",
                  flush=True)
    # сводка по направлениям
    print("\n===== МАТРИЦА (ok/всего) =====")
    kts = [k for k, _, _ in MATRIX]
    hdr = "чат".ljust(10) + "".join(k[:9].ljust(10) for k in
                                    dict.fromkeys(kts))
    print(hdr)
    for name, _, _ in CHATS:
        line = name.ljust(10)
        for k in dict.fromkeys(kts):
            sub = [r for r in rows if r["chat"] == name and r["kt"] == k]
            good = sum(1 for r in sub if r["ok"] == "ok")
            line += f"{good}/{len(sub)}".ljust(10)
        print(line)
    bad = [r for r in rows if r["ok"] != "ok"]
    total = len(rows)
    print(f"\nитого: {total - len(bad)}/{total} осмысленно, "
          f"провалов {len(bad)}")
    for r in bad[:25]:
        print(f"  ✗ [{r['chat']}] {r['kt']}: {r['q'][:52]} — {r['why']}"
              f" «{r['head'][:60]}»")
    out = ROOT / "matryoshka4" / "data" / "preflight" / "napravleniya.json"
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(rows, ensure_ascii=False, indent=1),
                       encoding="utf-8")
        print("отчёт:", out)
    except Exception:  # noqa: BLE001
        pass
    if "--strict" in sys.argv and bad:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
