"""Сведение правил и ответа GigaChat в итоговую карточку лота."""

import re

from .specs import CATEGORY_NAMES, VERDICTS

RANK = {"skip": 0, "maybe": 1, "buy": 2}


def _cap(verdict, limit):
    return verdict if RANK[verdict] <= RANK[limit] else limit


def merge(rules, ai, price):
    """Итог = осторожный: GigaChat уточняет, правила подстраховывают."""
    specs = dict(rules["specs"])
    model = rules["model"]
    category = rules["category"]
    city = rules["city"]
    home = rules["home"]
    reasons = []

    if ai:
        for k_ai, k in (("cpu", "cpu"), ("ram_gb", "ram_gb"), ("storage", "storage"), ("gpu", "gpu"), ("year", "year")):
            if not specs.get(k) and ai.get(k_ai):
                specs[k] = ai[k_ai]
        if specs.get("gpu") and re.search(r"intel|uhd|iris|встроен|integrat|vega\s*\d?$", str(specs["gpu"]), re.I):
            specs["gpu"] = None  # встроенная графика — не повод для значка видеокарты
        if ai.get("model") and (not model or len(str(ai["model"])) > len(model or "")):
            model = ai["model"]
        if category == "other" and ai.get("category") in CATEGORY_NAMES:
            category = ai["category"]
        if not city and ai.get("city") and home is None:
            city = ai["city"]

    market = rules["market_rules"]
    market_src = "rules"
    ai_market = ai.get("market_price") if ai else None
    if isinstance(ai_market, (int, float)) and ai_market > 0:
        # из двух оценок рынка берём меньшую — так вердикт осторожнее
        if not market or ai_market < market:
            market, market_src = float(ai_market), "ai"

    verdict = rules["verdict_rules"]
    if ai:
        v_ai = ai.get("verdict", "maybe")
        if rules["market_rules"]:
            verdict = min(verdict, v_ai, key=RANK.get)  # оба знают цену — берём строже
        else:
            verdict = v_ai
            if v_ai == "buy" and market and price > market * 0.7:
                verdict = "maybe"
        if ai.get("reason"):
            reasons.append(ai["reason"])
    rule_reasons = rules["reasons_rules"]
    if market:  # цену оценил GigaChat — «не хватает данных» уже неправда
        rule_reasons = [r for r in rule_reasons if not r.startswith("Не хватает данных")]
    reasons += [r for r in rule_reasons if r not in reasons][:3]

    codes = {f["code"] for f in rules["flags"]}
    if market and rules["items"] == 1 and price > market * 1.05:
        verdict = "skip"
        reasons.append(f"Дороже рынка б/у примерно на {round((price / market - 1) * 100)}%")
    year = specs.get("year")
    if isinstance(year, (int, float)) and year <= 2012:
        verdict = _cap(verdict, "maybe" if price < 2500 else "skip")
        reasons.append(f"Устройство ~{int(year)} года — сильно устарело")
    if market and market <= 3500 and rules["items"] == 1:
        verdict = "skip"
        reasons.append("Даже рабочее стоит копейки — смысла почти нет")
    if "broken" in codes:
        verdict = _cap(verdict, "maybe" if market and price <= market * 0.25 else "skip")
    if "unchecked" in codes or "bundle" in codes:
        verdict = _cap(verdict, "maybe")
    if "far" in codes and price < 8000:
        verdict = _cap(verdict, "maybe")

    if home is None and city:
        home = False
    flags = [f for f in rules["flags"] if not (f["code"] == "nocity" and city)]
    if home is False and not any(f["code"] == "far" for f in flags):
        flags.append({"code": "far", "text": "Далеко от Москвы"})

    return {
        "category": category,
        "category_name": CATEGORY_NAMES.get(category, "Другое"),
        "model": model,
        "specs": specs,
        "city": city,
        "home": home,
        "items": rules["items"],
        "flags": flags,
        "market": round(market, -2) if market else None,
        "market_src": market_src,
        "discount_to_market": round(1 - price / market, 2) if market else None,
        "verdict": verdict,
        "verdict_name": VERDICTS[verdict],
        "reasons": reasons[:4],
        "ai": bool(ai),
        "power": rules["power"] or (max(0, int(year) - 2008) * 8 + min(specs.get("ram_gb") or 0, 32) // 4
                                    if isinstance(year, (int, float)) else 0),
    }
