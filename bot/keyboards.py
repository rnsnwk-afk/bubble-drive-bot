from __future__ import annotations

from aiogram.types import InlineKeyboardMarkup as Kb
from aiogram.types import WebAppInfo

from bot.ui import DANGER, PRIMARY, SUCCESS, btn, markup


def app_button(url: str, label: str = "Открыть Drive", path: str = "", icon: str = "🗂", style: str = SUCCESS):
    return btn(label, icon, style=style, web_app=WebAppInfo(url=f"{url}/app/{path}"))


def open_app(url: str, label: str = "Открыть Drive", path: str = "") -> Kb | None:
    return markup([app_button(url, label, path)]) if url else None


def saved(url: str, file_id: int | None) -> Kb:
    row = []
    if url:
        row.append(app_button(url, "Открыть", f"?open=f{file_id}" if file_id else "", style=PRIMARY))
    if file_id:
        row.append(btn("Отменить", "🗑", style=DANGER, callback_data=f"undo:{file_id}"))
    return markup(row)


def premium(url: str) -> Kb | None:
    return markup([app_button(url, "Взять Premium", "?open=premium", icon="💎")]) if url else None


def results(files: list, url: str) -> Kb:
    rows = [[btn(f["name"][:48], None, callback_data=f"get:{f['id']}")] for f in files]
    if url:
        rows.append([app_button(url, "Все файлы", style=PRIMARY)])
    return markup(*rows)


def shared(token: str) -> Kb:
    # Telegram appends its launch data to the URL hash, so deep links into the app use ?open=…
    return markup([btn("Сохранить себе", "➕", style=SUCCESS, callback_data=f"save:{token}")])
