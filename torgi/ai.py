"""Оценка лота через GigaChat: уточнение характеристик и вердикт.

Каждый лот спрашивается один раз; ответ кэшируется в data/ai_cache.json.
Повторный запрос — только если цена упала сильнее, чем recheck_price_drop.
"""

import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

from .common import DATA, ROOT, load_json, log, save_json

OAUTH = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
CHAT = "https://api.giga.chat/v1/chat/completions"
CACHE = DATA / "ai_cache.json"
UA = {"User-Agent": "torgi-monitor/1.0"}

PROMPT = """Ты эксперт по б/у технике в России (декабрь 2026). Тебе дают описание лота с торгов по банкротству.
Покупатель — частное лицо из Москвы, берёт технику для себя. Оцени лот и ответь ТОЛЬКО JSON без пояснений:
{{
 "model": "короткое название устройства (бренд и модель) или null",
 "category": "laptop|phone|tablet|pc|console|other",
 "cpu": "процессор или null", "ram_gb": число или null, "storage": "например 512 ГБ SSD или null",
 "gpu": "дискретная видеокарта или null",
 "year": год выпуска модели числом — оцени по названию модели, даже если в тексте его нет (null только если модель совсем неизвестна),
 "city": "город, где находится имущество, или null",
 "market_price": примерная цена такого же б/у устройства в рабочем состоянии на Авито в рублях (число) или null,
 "verdict": "buy|maybe|skip",
 "reason": "1–2 коротких предложения по-русски: почему брать или не брать"
}}
Будь строгим и реалистичным: цены б/у на Авито ниже, чем кажется. Ориентиры (рабочее состояние, конец 2026):
ноутбук 2008–2012 года — 2–4 тыс.; ThinkPad T480/T490 — 18–28 тыс.; ноутбук на i5 10–11 поколения — 20–30 тыс.;
MacBook Air M1 — 40–45 тыс.; iPhone 11 — 14 тыс.; iPhone 13 — 27 тыс.; iPhone 15 — 45 тыс.;
Galaxy S22 — 20 тыс.; PlayStation 5 — 38 тыс.; офисный системный блок на i3/i5 6–8 поколения — 6–12 тыс.
Правила вердикта: buy — цена не выше ~70% рынка И технике не больше ~7 лет И нет признаков поломки;
maybe — есть смысл, но с оговорками; skip — дорого, устарело (старше ~10 лет), нерабочее или в лоте много лишнего.
Если в описании противоречия (например, модель и характеристики не совпадают — шаблонное описание) — скажи об этом в reason.

Лот: {text}
Вид торгов: {trade_type}
Текущая цена: {price} руб.
"""


class GigaChat:
    def __init__(self, cfg):
        g = cfg.get("gigachat") or {}
        self.key = cfg["secrets"]["giga_key"]
        self.enabled = bool(g.get("enabled", True) and self.key)
        self.model = g.get("model", "GigaChat-2-Pro")
        self.scope = g.get("scope", "GIGACHAT_API_PERS")
        ca = ROOT / g.get("ca_file", "russian_trusted_root_ca.cer")
        self.ctx = ssl.create_default_context(cafile=str(ca)) if ca.exists() else ssl.create_default_context()
        self.recheck = float(g.get("recheck_price_drop", 0.25))
        self.token, self.token_exp = None, 0
        self.cache = load_json(CACHE, {})
        self.calls = 0
        self.failed = False

    def _post(self, url, data, headers, timeout=60):
        req = urllib.request.Request(url, data=data, headers={**UA, **headers})
        with urllib.request.urlopen(req, context=self.ctx, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))

    def _auth(self):
        if self.token and time.time() < self.token_exp - 60:
            return self.token
        r = self._post(OAUTH, urllib.parse.urlencode({"scope": self.scope}).encode(), {
            "Authorization": "Basic " + self.key, "RqUID": str(uuid.uuid4()),
            "Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"})
        self.token = r["access_token"]
        self.token_exp = r.get("expires_at", 0) / 1000 or time.time() + 1700
        return self.token

    def ask(self, key, text, trade_type, price):
        """Вернуть оценку из кэша или спросить модель. None — если недоступно."""
        if not self.enabled or self.failed:
            return self.cache.get(key)
        cached = self.cache.get(key)
        if cached and price >= cached.get("_price", 0) * (1 - self.recheck):
            return cached
        try:
            body = json.dumps({
                "model": self.model,
                "messages": [{"role": "user", "content": PROMPT.format(
                    text=text[:1800], trade_type=trade_type, price=round(price))}],
                "temperature": 0.2, "max_tokens": 500,
            }).encode()
            r = self._post(CHAT, body, {"Authorization": "Bearer " + self._auth(),
                                        "Content-Type": "application/json", "Accept": "application/json"})
            self.calls += 1
            content = r["choices"][0]["message"]["content"]
            m = re.search(r"\{.*\}", content, re.S)
            data = json.loads(m.group(0)) if m else None
            if not isinstance(data, dict):
                log(f"GigaChat: не JSON для {key}: {content[:120]}")
                return cached
            if data.get("verdict") not in ("buy", "maybe", "skip"):
                data["verdict"] = "maybe"
            data["_price"] = price
            data["_model"] = self.model
            self.cache[key] = data
            return data
        except urllib.error.HTTPError as e:
            log(f"GigaChat: HTTP {e.code} {e.read()[:200]!r}")
            if e.code in (401, 402, 403):
                self.failed = True  # ключ/лимит — дальше не дёргаем
        except Exception as e:  # noqa: BLE001
            log(f"GigaChat: ошибка {e}")
            if isinstance(e, (urllib.error.URLError, ssl.SSLError)):
                self.failed = True
        return cached

    def save(self, keep_keys=None):
        if keep_keys is not None:  # не копим кэш по давно ушедшим лотам
            self.cache = {k: v for k, v in self.cache.items() if k in keep_keys}
        save_json(CACHE, self.cache)
