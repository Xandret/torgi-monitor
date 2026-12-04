"""Публикация данных для мини-приложения: docs/lots.json -> git push -> GitHub Pages."""

import os
import subprocess

from .common import ROOT, log


def _git(*args, check=True):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", check=check)


def push(message):
    if not (ROOT / ".git").exists():
        log("публикация: папка не является git-репозиторием — пропускаю")
        return False
    try:
        if os.environ.get("GITHUB_ACTIONS"):
            _git("config", "user.name", "torgi-bot")
            _git("config", "user.email", "torgi-bot@users.noreply.github.com")
        _git("add", "docs/lots.json", "data/")
        if not _git("diff", "--cached", "--quiet", check=False).returncode:
            log("публикация: данные не изменились")
            return True
        _git("commit", "-m", message)
        # если параллельно что-то запушили — подтягиваем и пробуем ещё раз
        r = _git("push", check=False)
        if r.returncode:
            _git("pull", "--rebase", "-X", "theirs", check=False)
            r = _git("push", check=False)
        if r.returncode:
            log(f"публикация: git push не удался: {r.stderr.strip()[:300]}")
            return False
        log("публикация: данные выложены на GitHub Pages")
        return True
    except subprocess.CalledProcessError as e:
        log(f"публикация: ошибка git {e.stderr.strip()[:300] if e.stderr else e}")
        return False
