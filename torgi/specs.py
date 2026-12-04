"""Разбор описания лота правилами: категория, характеристики, регион, флаги,
примерная рыночная цена б/у и оценка «брать / присмотреться / не брать».

Рыночные цены — грубая таблица цен б/у в РФ на конец 2026 года. Её задача —
отличить «даром» от «дороже Авито», а не назвать точную цену.
"""

import re

# ---------------------------------------------------------------- категории

CATEGORIES = [
    ("laptop", r"ноутбук|нетбук|macbook|thinkpad|ultrabook|ультрабук"),
    ("phone", r"iphone|айфон|смартфон|сотов\S* телефон|мобильн\S* телефон|galaxy [sazn]\d|redmi|poco|honor|pixel"),
    ("tablet", r"планшет|ipad|galaxy tab"),
    ("console", r"playstation|\bps[345]\b|xbox|nintendo|игров\S* приставк"),
    ("pc", r"системн\S* блок|моноблок|imac|mac mini|компьютер|\bпк\b|рабоч\S* станци"),
]
CATEGORY_NAMES = {"laptop": "Ноутбук", "phone": "Телефон", "tablet": "Планшет",
                  "console": "Приставка", "pc": "Компьютер", "other": "Другое"}


def category(text):
    head = text[:200].lower()
    for cat, pat in CATEGORIES:
        if re.search(pat, head, re.I):
            return cat
    for cat, pat in CATEGORIES:
        if re.search(pat, text, re.I):
            return cat
    return "other"


# ---------------------------------------------------------------- процессоры

# поколение Intel -> примерный год выхода
INTEL_YEAR = {1: 2010, 2: 2011, 3: 2012, 4: 2013, 5: 2015, 6: 2015, 7: 2016, 8: 2017,
              9: 2018, 10: 2019, 11: 2020, 12: 2022, 13: 2023, 14: 2024}
# серия Ryzen (первая цифра модели) -> «эквивалент поколения Intel»
RYZEN_EQ = {1: 7, 2: 8, 3: 9, 4: 10, 5: 11, 6: 12, 7: 12, 8: 14, 9: 14}


def parse_cpu(text):
    t = text.lower()
    m = re.search(r"core\s*ultra\s*([579])\s*(\d{3})", t)
    if m:
        return {"name": f"Core Ultra {m.group(1)} {m.group(2)}", "tier": int(m.group(1)), "gen": 14, "year": 2024}
    m = re.search(r"\bi([3579])[\s\-]?(\d{4,5})([a-z]{0,2}\d?)\b", t)
    if m:
        num = m.group(2)
        # 10510U, 12450H — 5 цифр: поколение = первые две; 1135G7 / 1065G7 — 4 цифры с G: тоже первые две
        two = len(num) == 5 or (m.group(3)[:1] == "g" and num[:2] in ("10", "11"))
        gen = int(num[:2]) if two else int(num[0])
        if gen > 14 or gen < 1:
            gen = None
        name = f"Core i{m.group(1)}-{num}{m.group(3).upper()}"
        return {"name": name, "tier": int(m.group(1)), "gen": gen, "year": INTEL_YEAR.get(gen)}
    m = re.search(r"ryzen\s*([3579])\s*(?:pro\s*)?(\d)(\d{3})([a-z]{0,2})", t)
    if m:
        series = int(m.group(2))
        gen = RYZEN_EQ.get(series)
        return {"name": f"Ryzen {m.group(1)} {m.group(2)}{m.group(3)}{m.group(4).upper()}",
                "tier": int(m.group(1)), "gen": gen, "year": 2016 + series}
    m = re.search(r"\b(apple\s*)?m([1-4])\s*(pro|max|ultra)?\b", t)
    if m and re.search(r"macbook|imac|mac mini|ipad|apple", t):
        n = int(m.group(2))
        return {"name": f"Apple M{n}" + (f" {m.group(3).title()}" if m.group(3) else ""),
                "tier": 7 if m.group(3) else 5, "gen": 11 + n, "year": 2019 + n, "apple": n}
    m = re.search(r"core\s*2\s*duo|c2d|pentium|celeron|atom|athlon|core\s*duo|amd\s*[ae]\d", t)
    if m:
        return {"name": m.group(0).title(), "tier": 1, "gen": 2, "year": None, "weak": True}
    m = re.search(r"\bi([3579])\b", t)
    if m:
        return {"name": f"Core i{m.group(1)}", "tier": int(m.group(1)), "gen": None, "year": None}
    return None


def parse_ram(text):
    t = text.lower()
    valid = (1, 2, 3, 4, 6, 8, 12, 16, 24, 32, 48, 64, 96, 128)
    for pat in (
        r"(\d{1,3})\s*(?:гб|gb)\s*(?:озу|ram|ddr|lpddr|оперативн)",
        r"(?:озу|оперативн\S*(?: памят\S*)?|\bram\b|memory)\D{0,12}?(\d{1,3})\s*(?:гб|gb|g\b)",
        r"(?:ddr\d|lpddr\d)\D{0,4}(\d{1,3})\s*(?:гб|gb)",
        r"/\s*(\d{1,2})\s*(?:гб|gb)\s*/",
    ):
        for m in re.finditer(pat, t):
            v = int(m.group(1))
            if v in valid:
                return v
    return None


def parse_storage(text):
    t = text.lower()
    m = re.search(r"(\d{1,2})\s*(?:тб|tb|тв)\b", t)
    if m:
        size = int(m.group(1)) * 1024
    else:
        m = re.search(r"(\d{3,4})\s*(?:гб|gb)", t)
        size = int(m.group(1)) if m and int(m.group(1)) >= 64 else None
    kind = "SSD" if re.search(r"ssd|nvme|m\.2|pcie|opal", t) else ("HDD" if re.search(r"hdd|жестк", t) else None)
    if size is None and kind is None:
        return None
    if size and size >= 1024 and size % 1024 == 0:
        label = f"{size // 1024} ТБ"
    else:
        label = f"{size} ГБ" if size else ""
    return (label + (" " + kind if kind else "")).strip()


def parse_gpu(text):
    m = re.search(r"(rtx|gtx)\s*-?\s*(\d{3,4})(\s*ti)?|radeon\s*(rx\s*)?(\d{3,4})(\s*xt)?|\bmx\s?(\d{3})", text, re.I)
    if not m:
        return None
    g = re.sub(r"\s+", " ", m.group(0)).upper().replace("RADEON", "Radeon")
    return g


def parse_phone(text):
    t = text.lower()
    m = re.search(r"(?:iphone|айфон)\s*(\d{1,2}|se|xr|xs|x)\s*(pro\s*max|pro|plus|mini|max)?", t)
    if m:
        return {"brand": "Apple", "model": f"iPhone {m.group(1).upper()}" + (f" {m.group(2).title()}" if m.group(2) else ""),
                "line": "iphone", "num": m.group(1), "suffix": (m.group(2) or "").replace(" ", "")}
    m = re.search(r"galaxy\s*([sazn])\s*(\d{1,3})\s*(ultra|plus|\+|fe)?", t)
    if m:
        return {"brand": "Samsung", "model": f"Galaxy {m.group(1).upper()}{m.group(2)}" + (f" {m.group(3).title()}" if m.group(3) else ""),
                "line": "galaxy_" + m.group(1), "num": m.group(2), "suffix": m.group(3) or ""}
    m = re.search(r"(redmi\s*note\s*\d+\s*(?:pro)?|redmi\s*\d+\w?|poco\s*[fxm]\d+\s*(?:pro)?|xiaomi\s*\d+\w*|honor\s*\d+\w*|pixel\s*\d+\w*)", t)
    if m:
        return {"brand": "", "model": m.group(1).title(), "line": "android", "num": "", "suffix": ""}
    return None


def parse_console(text):
    t = text.lower()
    for pat, name, price in [
        (r"ps\s*5|playstation\s*5", "PlayStation 5", 40000),
        (r"ps\s*4\s*pro|playstation\s*4\s*pro", "PlayStation 4 Pro", 17000),
        (r"ps\s*4|playstation\s*4", "PlayStation 4", 12000),
        (r"xbox\s*series\s*x", "Xbox Series X", 40000),
        (r"xbox\s*series\s*s", "Xbox Series S", 22000),
        (r"xbox\s*one", "Xbox One", 9000),
        (r"switch\s*oled", "Nintendo Switch OLED", 22000),
        (r"switch", "Nintendo Switch", 17000),
    ]:
        if re.search(pat, t):
            return name, price
    return None


def parse_brand_model(text, cat):
    """Короткое имя устройства для заголовка карточки и поиска картинки."""
    head = text[:220]
    pats = [
        r"(macbook\s*(?:air|pro)?(?:\s*\d{2}[\"”]?)?)",
        r"(thinkpad\s*[a-z]?\d{1,3}[a-z]{0,2}(?:\s*(?:yoga|carbon|gen\s*\d))?)",
        r"((?:lenovo|asus|acer|hp|dell|msi|huawei|honor|xiaomi|apple|samsung|sony|fujitsu(?:-siemens)?|toshiba|dexp|digma|irbis|gigabyte|razer|microsoft)"
        r"\s+[A-Za-z0-9][A-Za-z0-9\-]*(?:\s+[A-Za-z0-9][A-Za-z0-9\-]*){0,2})",
    ]
    for p in pats:
        m = re.search(p, head, re.I)
        if m:
            s = re.sub(r"\s+", " ", m.group(1)).strip(" ,.;:()")
            s = re.split(r"\s(?:порядок|ознакомлен|инв|№|серийн|s/n|с\.н)", s, flags=re.I)[0]
            s = re.sub(r"\s+\d{1,2}$", "", s)  # «ASUS M515DA 1» — хвост-количество
            return s[:60]
    return None


# ---------------------------------------------------------------- регион, флаги

CITY_RE = re.compile(r"(?:г\.|город|гор\.)\s*((?:Нижний|Великий|Набережные|Старый|Новый|Сергиев|Павловский|Орехово)\s[А-ЯЁ][а-яё]+"
                     r"|[А-ЯЁ][а-яё]+(?:-[А-ЯЁа-яё][а-яё]+)*)")


LOCATION_RE = re.compile(
    r"(?:местонахожд\w*(?: имущества)?|имущество (?:находится|расположено)|находящ\w+|расположен\w* по адресу|"
    r"по месту (?:его )?нахождения[^:]{0,40}?по адресу)[\s:,\-–]*(.{0,120})", re.I)


def region(text, home_pat):
    # сначала — где лежит само имущество (а не офис организатора торгов)
    for m in LOCATION_RE.finditer(text):
        part = m.group(1)
        h = re.search(home_pat, part, re.I)
        c = CITY_RE.search(part) or re.search(r"([А-ЯЁ][а-яё]+(?:ская|ский)\s+обл\w*)", part)
        # что упомянуто раньше, то и место имущества
        if h and (not c or h.start() <= c.start() or re.search(home_pat, c.group(0), re.I)):
            return True, None
        if c:
            return False, c.group(1)
    if re.search(home_pat, text, re.I):
        return True, None
    m = CITY_RE.search(text)
    if m:
        return False, m.group(1)
    m = re.search(r"([А-ЯЁ][а-яё]+(?:ская|ский|ской)\s+обл\w*|[А-ЯЁ][а-яё]+ский\s+край|Республик\w+\s+[А-ЯЁ][а-яё]+)", text)
    if m:
        return False, m.group(1)
    return None, None


FLAG_RULES = [
    ("broken", r"нерабоч|неисправ|не работает|не включается|на запчасти|разбит|треснут|некомплект|"
               r"неудовлетворительн|требует ремонт|залит|без матриц|без экран"),
    ("unchecked", r"работоспособность не проверял|не проверен|потерян товарный вид|годные остатки|"
                  r"состояние неизвестн|без зарядн|без аккумулятор|без бп\b|без блока питания"),
]


def flags_for(text, trade_type, home, items_count):
    flags = []
    t = text.lower()
    if re.search(FLAG_RULES[0][1], t):
        flags.append({"code": "broken", "text": "Нерабочее / некомплект"})
    elif re.search(FLAG_RULES[1][1], t):
        flags.append({"code": "unchecked", "text": "Состояние не проверялось"})
    if "аукцион" in (trade_type or "").lower():
        flags.append({"code": "auction", "text": "Аукцион: цена может вырасти"})
    if items_count > 1:
        flags.append({"code": "bundle", "text": f"Сборный лот: ~{items_count} предметов"})
    if home is False:
        flags.append({"code": "far", "text": "Далеко от Москвы"})
    elif home is None:
        flags.append({"code": "nocity", "text": "Место не указано"})
    return flags


def items_count(text):
    """Сколько предметов в лоте — грубо."""
    t = text.lower()
    total = 0
    for m in re.finditer(r"(\d{1,3})\s*(?:шт|ед\b|единиц|штук)", t):
        total += int(m.group(1))
    devices = len(re.findall(r"ноутбук|монитор|системн\S* блок|принтер|мфу|телефон|планшет|компьютер|клавиатур|сканер", t[:1500]))
    return max(total, devices, 1)


# ---------------------------------------------------------------- рыночная цена

def laptop_price(cpu, gpu, brand_model):
    if not cpu:
        return None
    if cpu.get("apple"):
        return {1: 42000, 2: 58000, 3: 78000, 4: 100000}[cpu["apple"]] * (1.4 if cpu["tier"] == 7 else 1)
    if cpu.get("weak"):
        return 3000
    gen = cpu.get("gen")
    if gen is None:
        base = 10000
    elif gen <= 3:
        base = 4000
    elif gen <= 5:
        base = 7000
    elif gen <= 7:
        base = 11000
    elif gen <= 9:
        base = 17000
    elif gen <= 11:
        base = 25000
    elif gen <= 13:
        base = 38000
    else:
        base = 60000
    base *= {3: 0.8, 5: 1.0, 7: 1.25, 9: 1.5}.get(cpu.get("tier"), 1.0)
    if gpu and re.search(r"RTX|GTX|RX", gpu):
        base *= 1.4
    if brand_model and re.search(r"thinkpad|latitude|elitebook|zenbook|xps", brand_model, re.I):
        base *= 1.1
    return round(base, -2)


IPHONE = {"6": 3000, "7": 4500, "8": 6000, "SE": 8000, "X": 9000, "XR": 10000, "XS": 11000,
          "11": 15000, "12": 20000, "13": 28000, "14": 35000, "15": 48000, "16": 65000, "17": 85000}
GALAXY_S = {8: 5000, 9: 6000, 10: 8000, 20: 12000, 21: 16000, 22: 22000, 23: 30000, 24: 42000, 25: 60000}


def phone_price(ph):
    if not ph:
        return None
    if ph["line"] == "iphone":
        base = IPHONE.get(ph["num"].upper())
        if not base:
            return None
        mult = {"promax": 1.45, "pro": 1.3, "plus": 1.1, "mini": 0.85, "max": 1.2}.get(ph["suffix"], 1)
        return round(base * mult, -2)
    if ph["line"] == "galaxy_s":
        base = GALAXY_S.get(int(ph["num"])) if ph["num"].isdigit() else None
        if base and ph["suffix"].lower() == "ultra":
            base *= 1.4
        return base
    if ph["line"] == "galaxy_a":
        n = int(ph["num"]) if ph["num"].isdigit() else 0
        return 5000 if n < 30 else (9000 if n < 50 else 14000)
    if ph["line"] == "galaxy_z":
        return 25000
    return None


def pc_price(cpu, gpu):
    if not cpu and not gpu:
        return None
    p = laptop_price(cpu, None, None) or 8000
    if gpu:
        m = re.search(r"(\d{3,4})", gpu)
        n = int(m.group(1)) if m else 0
        if "RTX" in gpu:
            # 2060 -> серия 20, 3070 -> 30, 4060 -> 40 ...
            p += {20: 12000, 30: 18000, 40: 35000, 50: 55000}.get(n // 100 if n >= 1000 else 0, 15000)
        elif "GTX" in gpu:
            p += 5000
        elif "RX" in gpu:
            p += 8000
    return round(p, -2)


# ---------------------------------------------------------------- итог

VERDICTS = {"buy": "Брать", "maybe": "Присмотреться", "skip": "Не брать"}


def analyze(text, trade_type, price, home_pat):
    cat = category(text)
    cpu = parse_cpu(text)
    gpu = parse_gpu(text)
    ram = parse_ram(text)
    storage = parse_storage(text)
    phone = parse_phone(text) if cat in ("phone", "tablet") else None
    console = parse_console(text) if cat == "console" else None
    model = (phone or {}).get("model") or (console[0] if console else None) or parse_brand_model(text, cat)
    home, city = region(text, home_pat)
    count = items_count(text)
    flags = flags_for(text, trade_type, home, count)

    market = None
    if cat == "laptop":
        market = laptop_price(cpu, gpu, model)
    elif cat == "phone":
        market = phone_price(phone)
    elif cat == "pc":
        market = pc_price(cpu, gpu)
    elif cat == "console" and console:
        market = console[1]
    elif cat == "tablet":
        market = 15000 if re.search(r"ipad", text, re.I) else 5000

    codes = {f["code"] for f in flags}
    reasons = []
    if cpu and cpu.get("weak"):
        reasons.append("Слабое или очень старое железо")
    elif cpu and cpu.get("year") and cpu["year"] <= 2013:
        reasons.append(f"Железо ~{cpu['year']} года — сильно устарело")

    if market and price and count == 1:
        ratio = price / market
        if ratio <= 0.6:
            verdict = "buy"
            reasons.insert(0, f"Цена ~{round(ratio * 100)}% от рынка б/у (~{market:,.0f} ₽)".replace(",", " "))
        elif ratio <= 0.9:
            verdict = "maybe"
            reasons.insert(0, f"Цена близка к рынку б/у (~{market:,.0f} ₽)".replace(",", " "))
        else:
            verdict = "skip"
            reasons.insert(0, f"Дороже или как на рынке б/у (~{market:,.0f} ₽)".replace(",", " "))
    else:
        verdict = "maybe"
        if count > 1:
            reasons.insert(0, "Сборный лот — выгода зависит от того, что сможешь продать")
        else:
            reasons.insert(0, "Не хватает данных для оценки цены")

    if cpu and (cpu.get("weak") or (cpu.get("year") and cpu["year"] <= 2013)) and price and price > 3000 and count == 1:
        verdict = "skip"
    if "broken" in codes:
        verdict = "skip" if verdict != "buy" or not market or price > market * 0.25 else "maybe"
        reasons.append("Нерабочее: имеет смысл только на запчасти")
    elif "unchecked" in codes and verdict == "buy":
        verdict = "maybe"
        reasons.append("Состояние неизвестно — риск")
    if "far" in codes and verdict == "buy" and price and price < 8000:
        verdict = "maybe"
        reasons.append("Дорога может съесть выгоду")

    # «мощность» для сортировки: эквивалент поколения + бонусы
    power = 0
    if cpu:
        power = (cpu.get("gen") or 4) * 10 + (cpu.get("tier") or 3) * 2
    if gpu:
        power += 15
    if ram:
        power += min(ram, 32) // 4
    if phone and phone.get("num", "").isdigit():
        power = int(phone["num"]) * 5

    return {
        "category": cat,
        "category_name": CATEGORY_NAMES[cat],
        "model": model,
        "specs": {
            "cpu": cpu["name"] if cpu else None,
            "year": cpu.get("year") if cpu else None,
            "ram_gb": ram,
            "storage": storage,
            "gpu": gpu,
        },
        "home": home,
        "city": city,
        "items": count,
        "flags": flags,
        "market_rules": market,
        "verdict_rules": verdict,
        "reasons_rules": reasons,
        "power": power,
    }
