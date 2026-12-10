from __future__ import annotations

from datetime import datetime
from html import escape
from typing import Any

from bot.ui import LINE, bar, e

KIND_ICON = {"photo": "🎨", "video": "🎮", "animation": "✨", "audio": "🎟", "voice": "💬", "video_note": "🎯",
             "document": "📦"}


def h(t: Any) -> str:
    return escape(str(t or ""), quote=False)


def size(n: int) -> str:
    for unit, k in (("ГБ", 1024 ** 3), ("МБ", 1024 ** 2), ("КБ", 1024)):
        if n >= k:
            v = n / k
            return f"{v:.1f} {unit}".replace(".0 ", " ").replace(".", ",")
    return f"{n} Б"


def quota_line(q: dict) -> str:
    pct = min(100, round(100 * q["used"] / q["limit"])) if q["limit"] else 0
    return f"{bar(q['used'], q['limit'])} {size(q['used'])} из {size(q['limit'])} · {pct}%"


def welcome(cfg: Any, name: str, q: dict) -> str:
    plan = (f"{e('💎')} Premium до <b>{datetime.fromtimestamp(q['premium_until']):%d.%m.%Y}</b>"
            if q["premium_until"] else f"{e('🎁')} Бесплатно <b>{cfg.free_gb} ГБ</b>, с Premium до 100 ГБ")
    return (f"{e('🗂')} <b>{h(cfg.brand)}</b>\n<i>облако для файлов прямо в Telegram</i>\n{LINE}\n"
            f"Привет, <b>{h(name)}</b>! {e('👋')}\n\n"
            f"{e('📦')} Кидай сюда документы, фото, видео, музыку и голосовые: всё сохранится в облако\n"
            f"{e('🔍')} Напиши название, и я найду файл\n"
            f"{e('🔗')} Делись файлами по ссылке, даже большими, до 2 ГБ\n\n"
            f"{plan}\n<code>{quota_line(q)}</code>\n\n"
            f"Папки, поиск и превью в приложении {e('👇')}")


NO_WEBAPP = f"{e('⚠️')} Приложение временно недоступно, но файлы можно присылать сюда как обычно."


def saved(items: list[tuple[str, int, str]], folder: str, q: dict) -> str:
    if len(items) == 1:
        name, sz, kind = items[0]
        head = f"{e('✅')} <b>Сохранено</b>\n{e(KIND_ICON.get(kind, '📦'))} {h(name)} · {size(sz)}"
    else:
        total = sum(x[1] for x in items)
        head = f"{e('✅')} <b>Сохранено файлов: {len(items)}</b> · {size(total)}"
    return f"{head}\n{e('🗂')} Папка: <b>{h(folder)}</b>\n<code>{quota_line(q)}</code>"


def over_quota(q: dict, name: str) -> str:
    return (f"{e('⚠️')} <b>Не хватает места</b> для «{h(name)}»\n"
            f"<code>{quota_line(q)}</code>\n\n"
            f"Удали ненужное или возьми Premium: 100 ГБ за пару минут {e('💎')}")


def undone(name: str) -> str:
    return f"{e('🗑')} Убрал «{h(name)}» из облака"


def search(q: str, n: int) -> str:
    if not n:
        return f"{e('🔍')} По запросу «{h(q)}» ничего нет. Проверь название или посмотри в приложении."
    return f"{e('🔍')} Нашёл по запросу «{h(q)}»: <b>{n}</b>. Нажми, чтобы получить файл:"


def shared_caption(owner: str, name: str) -> str:
    return f"{e('🔗')} <b>{h(owner)}</b> поделился файлом\n{h(name)}"


def moved_away(res: dict) -> str:
    return (f"{e('🔑')} <b>Файлы перенесены на другой аккаунт</b>\n"
            f"По ключу восстановления перенесено файлов: {res['files']}, папок: {res['folders']}.\n\n"
            f"Если это был не ты, срочно напиши в поддержку.")


RESTORE_HELP = (f"{e('🔑')} <b>Восстановление доступа</b>\n"
                "Если старый аккаунт Telegram потерян, открой приложение, раздел «Профиль» → «Восстановить по ключу», "
                "и введи ключ восстановления. Файлы, папки и Premium перейдут на этот аккаунт.")


SHARE_GONE = f"{e('🔒')} Ссылка больше не работает: владелец закрыл доступ или удалил файл."


def paid(o: Any, user: Any) -> str:
    until = datetime.fromtimestamp(user["premium_until"]).strftime("%d.%m.%Y")
    return (f"{e('🎉')} <b>Premium включён!</b>\n{LINE}\n"
            f"{e('💎')} {o['gb']} ГБ до <b>{until}</b> · {o['stars']} ⭐\n\n"
            f"Спасибо! Места теперь хватит на всё {e('🚀')}")


def admin_sale(o: Any, user: Any) -> str:
    who = f"@{h(user['username'])}" if user["username"] else f"<code>{o['user_id']}</code>"
    return f"{e('💰')} <b>Premium #{o['id']}</b>: {who} · {o['plan_id']} · {o['stars']} ⭐"


def admin_unmatched(user_id: int, total: int, charge: str) -> str:
    return (f"{e('⚠️')} <b>Платёж Stars без заказа</b>\nОт <code>{user_id}</code>, {total} ⭐\n"
            f"charge: <code>{h(charge)}</code>. Проверь и при необходимости верни.")


def admin(st: dict, cfg: Any) -> str:
    return (f"{e('⚙️')} <b>{h(cfg.brand)} · админ</b>\n{LINE}\n"
            f"{e('👥')} Пользователей: <b>{st['users']}</b> · Premium: <b>{st['premium']}</b>\n"
            f"{e('📦')} Файлов: <b>{st['files']}</b> · {size(st['bytes'])}\n"
            f"{e('💰')} За 30 дней: <b>{st['stars30']}</b> ⭐")
