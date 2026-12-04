"""Пути, настройки, лог и мелкие помощники."""

import html
import json
import os
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DOCS = ROOT / "docs"
LOG = ROOT / "monitor.log"

DATA.mkdir(exist_ok=True)
DOCS.mkdir(exist_ok=True)


def log(msg):
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {msg}"
    print(line, flush=True)
    try:
        with LOG.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def load_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def save_json(path, obj, pretty=False):
    Path(path).write_text(
        json.dumps(obj, ensure_ascii=False, indent=1 if pretty else None, separators=None if pretty else (",", ":")),
        encoding="utf-8",
    )


def load_settings():
    """settings.json (публичное) + секреты из secrets.json или переменных окружения."""
    cfg = load_json(ROOT / "settings.json", {})
    sec = load_json(ROOT / "secrets.json", {})
    cfg["secrets"] = {
        "tg_token": os.environ.get("TG_BOT_TOKEN") or sec.get("telegram_bot_token", ""),
        "tg_chat": os.environ.get("TG_CHAT_ID") or sec.get("telegram_chat_id", ""),
        "giga_key": os.environ.get("GIGACHAT_AUTH_KEY") or sec.get("gigachat_auth_key", ""),
    }
    return cfg


def clean(text):
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def rub(x):
    return f"{float(x):,.0f}".replace(",", " ") + " ₽"


def parse_num(s):
    s = (s or "").replace("\xa0", "").replace(" ", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None
