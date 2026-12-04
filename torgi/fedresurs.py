"""Работа с открытым API fedresurs.ru (тот же, что использует сайт)."""

import json
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime

from .common import clean, log, parse_num

API = "https://fedresurs.ru/backend/biddings"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
    "Accept": "application/json",
    "Referer": "https://fedresurs.ru/biddings",
}
PAUSE = 0.4  # пауза между запросами, чтобы не нагружать сайт


def get_json(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            if i == tries - 1:
                log(f"ошибка запроса {url[:120]}: {e}")
                return None
            time.sleep(3 * (i + 1))
        finally:
            time.sleep(PAUSE)


def search(word, today):
    """Открытые торги по слову, у которых приём заявок ещё не закончился."""
    found = {}
    for offset in range(0, 500, 50):
        q = urllib.parse.urlencode({
            "limit": 50, "offset": offset, "searchString": word,
            "onlyAvailableToParticipate": "true",
        })
        page = (get_json(f"{API}?{q}") or {}).get("pageData") or []
        for t in page:
            if (t.get("dateFinish") or "") >= today:
                found[t["guid"]] = t
        if len(page) < 50:
            break
    return found


def lots(guid):
    return (get_json(f"{API}/{guid}/lots?limit=50&offset=0") or {}).get("pageData") or []


def details(guid):
    return get_json(f"{API}/{guid}") or {}


def price_schedule(lot):
    """График снижения цены публичного предложения: [(начало, конец, цена)]."""
    rows = re.findall(r"<tr>(.*?)</tr>", lot.get("priceReduction") or "", flags=re.S)
    out = []
    for row in rows[1:]:
        cells = [clean(c) for c in re.findall(r"<td>(.*?)</td>", row, flags=re.S)]
        if len(cells) < 7:
            continue
        try:
            start = datetime.strptime(cells[0][:16], "%d.%m.%Y %H:%M")
            end = datetime.strptime(cells[3][:16], "%d.%m.%Y %H:%M")
        except ValueError:
            continue
        price = parse_num(cells[6])
        if price is not None:
            out.append((start, end, price))
    return out


def current_price(lot, now):
    """(текущая цена, следующая цена, дата следующего снижения, минимальная цена графика)."""
    sched = price_schedule(lot)
    if not sched:
        return lot.get("startPrice"), None, None, None
    cur = None
    nxt = (None, None)
    for i, (s, e, p) in enumerate(sched):
        if s <= now < e:
            cur = p
            if i + 1 < len(sched):
                nxt = (sched[i + 1][2], sched[i + 1][0])
            break
        if s <= now:
            cur = p
    if cur is None:  # торги ещё не начались
        cur = sched[0][2]
        if len(sched) > 1:
            nxt = (sched[1][2], sched[1][0])
    return cur, nxt[0], nxt[1], min(p for _, _, p in sched)
