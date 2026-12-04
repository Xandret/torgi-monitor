"""Уведомления: Telegram (с кнопкой мини-приложения) и всплывашка Windows."""

import json
import os
import subprocess
import urllib.parse
import urllib.request

from .common import log, rub

EMOJI = {"buy": "🟢", "maybe": "🟡", "skip": "🔴"}


def _tg(token, method, payload):
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def setup_menu_button(cfg):
    """Кнопка «Лоты» слева от поля ввода в чате с ботом."""
    s = cfg["secrets"]
    if not (s["tg_token"] and s["tg_chat"] and cfg.get("webapp_url")):
        return
    try:
        _tg(s["tg_token"], "setChatMenuButton", {
            "chat_id": int(s["tg_chat"]),
            "menu_button": {"type": "web_app", "text": "Лоты", "web_app": {"url": cfg["webapp_url"]}}})
    except Exception as e:  # noqa: BLE001
        log(f"Telegram: не удалось поставить кнопку меню: {e}")


def telegram(cfg, items):
    s = cfg["secrets"]
    if not (s["tg_token"] and s["tg_chat"]) or not items:
        return
    url = cfg.get("webapp_url")
    for start in range(0, len(items), 10):
        chunk = items[start:start + 10]
        lines = [f"🆕 Новые лоты на торгах: {len(items)}" if start == 0 else "…продолжение"]
        for it in chunk:
            where = it.get("city") or ("Москва/МО" if it.get("home") else "")
            title = it.get("model") or it["text"][:60]
            lines.append(
                f"\n{EMOJI[it['verdict']]} {it['verdict_name']} · {rub(it['price'])} — {title}"
                + (f" ({where})" if where else "")
                + (f"\n   {it['reasons'][0][:140]}" if it.get("reasons") else "")
                + (f"\n   приём заявок до {it['finish']}" if it.get("finish") else ""))
        payload = {"chat_id": int(s["tg_chat"]), "text": "\n".join(lines), "disable_web_page_preview": True}
        if url:
            payload["reply_markup"] = {"inline_keyboard": [[{"text": "📱 Открыть в приложении", "web_app": {"url": url}}]]}
        try:
            _tg(s["tg_token"], "sendMessage", payload)
        except Exception as e:  # noqa: BLE001
            log(f"Telegram: ошибка отправки: {e}")


def windows(title, text):
    if os.name != "nt" or os.environ.get("GITHUB_ACTIONS"):
        return
    title, text = title.replace("'", ""), text.replace("'", "")
    ps = (
        "Add-Type -AssemblyName System.Windows.Forms;"
        "$n=New-Object System.Windows.Forms.NotifyIcon;"
        "$n.Icon=[System.Drawing.SystemIcons]::Information;$n.Visible=$true;"
        f"$n.ShowBalloonTip(15000,'{title}','{text}','Info');Start-Sleep 16;$n.Dispose()"
    )
    try:
        subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as e:  # noqa: BLE001
        log(f"не удалось показать уведомление: {e}")
