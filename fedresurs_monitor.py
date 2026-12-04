"""Мониторинг техники на торгах по банкротству (fedresurs.ru) + данные для мини-приложения.

Что делает за один запуск:
  1. ищет открытые торги по словам из settings.json;
  2. берёт лоты с техникой не дороже collect_max_price (цена — текущая, по графику снижения);
  3. разбирает характеристики правилами, уточняет и оценивает через GigaChat (с кэшем);
  4. подбирает картинку модели;
  5. пишет docs/lots.json и выкладывает его на GitHub Pages (мини-приложение читает его);
  6. о новых лотах до notify_max_price шлёт сообщение в Telegram.

Запуск:  python fedresurs_monitor.py               — обычная проверка
         python fedresurs_monitor.py --quiet       — без уведомлений
         python fedresurs_monitor.py --no-publish  — не выкладывать на GitHub
         python fedresurs_monitor.py --reset       — забыть, о чём уже уведомляли
"""

import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from torgi import fedresurs, notify, publish
from torgi.ai import GigaChat
from torgi.common import DATA, DOCS, clean, load_json, load_settings, log, save_json
from torgi.images import Images
from torgi.specs import analyze
from torgi.verdict import merge

STATE = DATA / "state.json"


def progress(msg):
    if sys.stdout.isatty():
        print("\r" + msg.ljust(60), end="", flush=True)


def main():
    cfg = load_settings()
    argv = set(sys.argv[1:])
    now = datetime.now()
    today = now.strftime("%Y-%m-%d")

    state = load_json(STATE, {})
    if "seen" in state and "notified" not in state:  # перенос со старой версии скрипта
        state = {"notified": state["seen"], "first_seen": {}}
    if "--reset" in argv:
        state["notified"] = []
    notified = set(state.get("notified", []))
    first_seen = state.get("first_seen", {})

    must = re.compile(cfg["must_match"], re.I)
    exclude = re.compile(cfg["exclude"], re.I) if cfg.get("exclude") else None
    collect_max = float(cfg.get("collect_max_price", 100000))
    notify_max = float(cfg.get("notify_max_price", 35000))
    home_pat = cfg["home_region"]["patterns"]

    # 1. поиск торгов
    biddings = {}
    words = cfg["search_words"]
    for i, w in enumerate(words, 1):
        progress(f"Поиск {i}/{len(words)}: {w}")
        biddings.update(fedresurs.search(w, today))
    progress("")
    log(f"торгов по словам: {len(biddings)}")

    # 2–4. лоты, разбор, GigaChat, картинки
    ai = GigaChat(cfg)
    img = Images(cfg.get("images", True))
    items = []
    for n, (guid, t) in enumerate(biddings.items(), 1):
        progress(f"Лоты {n}/{len(biddings)} · GigaChat: {ai.calls}")
        det = None
        for lot in fedresurs.lots(guid):
            if (lot.get("status") or {}).get("code") != "ApplicationSessionStarted":
                continue
            text = clean(lot.get("tradeObject"))
            if not must.search(text) or (exclude and exclude.search(text[:120])):
                continue
            price, next_price, next_date, min_price = fedresurs.current_price(lot, now)
            if price is None or price > collect_max:
                continue
            if det is None:
                det = fedresurs.details(guid)
            key = f"{guid}:{lot.get('number')}"
            trade_type = t.get("type") or ""
            rules = analyze(text, trade_type, price, home_pat)
            card = merge(rules, ai.ask(key, text, trade_type, price), price)
            image = img.find(card["model"], card["category"])
            place = det.get("tradePlace") or t.get("tradePlace") or {}
            app_end = ((det.get("applicationPeriod") or {}).get("endDate") or t.get("dateFinish") or "")[:16]
            first_seen.setdefault(key, today)
            items.append({
                "key": key,
                "price": price,
                "start_price": lot.get("startPrice"),
                "next_price": next_price,
                "next_date": next_date.strftime("%Y-%m-%d %H:%M") if next_date else None,
                "min_price": min_price,
                "deposit": lot.get("advance"),
                "type": trade_type,
                "place": place.get("name") or "",
                "place_url": place.get("url") or "",
                "finish": app_end.replace("T", " "),
                "url": f"https://fedresurs.ru/biddings/{guid}",
                "number": t.get("number"),
                "lot_number": lot.get("number"),
                "debtor_type": "физлицо" if (t.get("bankrupt") or {}).get("type") == "Person" else "компания",
                "text": text[:1500],
                "image": image,
                "first_seen": first_seen[key],
                **card,
            })
    progress("")
    log(f"лотов с техникой до {collect_max:,.0f} ₽: {len(items)}, запросов к GigaChat: {ai.calls}".replace(",", " "))

    # 5. данные для мини-приложения
    keys = {it["key"] for it in items}
    save_json(DOCS / "lots.json", {
        "updated": now.strftime("%Y-%m-%d %H:%M"),
        "notify_max_price": notify_max,
        "home_region": cfg["home_region"]["name"],
        "lots": sorted(items, key=lambda x: x["price"]),
    })
    ai.save(keep_keys=keys)
    img.save()

    # 6. уведомления о новых
    fresh = [it for it in items
             if it["key"] not in notified and it["price"] <= notify_max
             and not (cfg.get("notify_skip_bad", True) and it["verdict"] == "skip")]
    order = {"buy": 0, "maybe": 1, "skip": 2}
    fresh.sort(key=lambda x: (order[x["verdict"]], x["price"]))
    # храним только актуальные лоты, чтобы файл не рос бесконечно
    state = {"notified": sorted((notified | {it["key"] for it in fresh}) & keys),
             "first_seen": {k: v for k, v in first_seen.items() if k in keys}}
    save_json(STATE, state)
    log(f"новых для уведомления: {len(fresh)}")

    if cfg.get("publish_to_github", True) and "--no-publish" not in argv:
        publish.push(f"Обновление лотов {now:%Y-%m-%d %H:%M}")

    if "--quiet" not in argv:
        notify.setup_menu_button(cfg)
        if fresh:
            notify.telegram(cfg, fresh)
            if cfg.get("windows_notification", True):
                notify.windows("Торги по банкротству", f"Новых лотов: {len(fresh)}. Смотри в Telegram")


if __name__ == "__main__":
    main()
