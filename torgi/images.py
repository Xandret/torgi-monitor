"""Картинка модели через официальный API Wikimedia Commons.

Ищется один раз на модель, результат (в том числе «не нашлось») кэшируется
в data/img_cache.json. Если картинки нет — карточка покажет иконку категории.
"""

import json
import re
import time
import urllib.parse
import urllib.request

from .common import DATA, load_json, log, save_json

CACHE = DATA / "img_cache.json"
API = "https://commons.wikimedia.org/w/api.php"
UA = {"User-Agent": "torgi-monitor/1.0 (personal bankruptcy-auction tracker; github.com/xandret/torgi-monitor)"}
BAD = re.compile(r"logo|icon|diagram|chart|screenshot|keyboard|motherboard|board|chip|die\b|map\b|svg$", re.I)


class Images:
    def __init__(self, enabled=True):
        self.enabled = enabled
        self.cache = load_json(CACHE, {})
        self.broken = False

    def _search(self, query):
        params = {
            "action": "query", "format": "json", "generator": "search",
            "gsrsearch": f"{query} filetype:bitmap", "gsrnamespace": 6, "gsrlimit": 8,
            "prop": "imageinfo", "iiprop": "url|mime", "iiurlwidth": 320,
        }
        req = urllib.request.Request(API + "?" + urllib.parse.urlencode(params), headers=UA)
        with urllib.request.urlopen(req, timeout=20) as r:
            pages = (json.loads(r.read().decode("utf-8")).get("query") or {}).get("pages") or {}
        good = []
        for p in sorted(pages.values(), key=lambda x: x.get("index", 99)):
            info = (p.get("imageinfo") or [{}])[0]
            if BAD.search(p.get("title", "")) or not info.get("mime", "").startswith("image/"):
                continue
            if info.get("thumburl"):
                good.append((p.get("title", ""), info["thumburl"].split("?")[0]))
        return good

    @staticmethod
    def _norm(s):
        return re.sub(r"[^a-z0-9]", "", s.lower())

    def find(self, model, category):
        """{'url': ..., 'exact': bool} или None. exact — в названии файла есть сама модель."""
        if not model or len(model) < 4:
            return None
        key = model.lower()
        if key in self.cache:
            return self.cache[key]
        if not self.enabled or self.broken:
            return None
        # отличительный кусок модели: «T490s», «5103», «13 Pro» -> «13pro»
        tokens = [w for w in model.split() if re.search(r"\d", w)]
        marker = self._norm(" ".join(tokens)) if tokens else self._norm(model.split()[-1])
        result = None
        try:
            words = model.split()
            for q in [model] + ([" ".join(words[:-1])] if len(words) > 2 else []):
                found = self._search(q)
                time.sleep(0.5)
                exact = [u for t, u in found if marker and marker in self._norm(t)]
                if exact:
                    result = {"url": exact[0], "exact": True}
                    break
                if found and not result:
                    result = {"url": found[0][1], "exact": False}
        except Exception as e:  # noqa: BLE001
            log(f"картинки: Wikimedia не ответил ({e}) — показываю иконки")
            self.broken = True
            return None
        self.cache[key] = result
        return result

    def save(self):
        save_json(CACHE, self.cache)
