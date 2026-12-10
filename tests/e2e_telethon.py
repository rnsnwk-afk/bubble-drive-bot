"""Careful live e2e from ONE real account (low volume, pauses, harmless content only).

    API_ID=... API_HASH=... ADMIN_SESSION=... BOT_USERNAME=... python -m tests.e2e_telethon

Rules (see project notes): no spam-like texts, no links, no groups, no other people,
~10 actions with pauses so it looks like a person using the bot.
"""
from __future__ import annotations

import asyncio
import io
import json
import os
import urllib.parse
import urllib.request as u

from PIL import Image, ImageDraw
from telethon import TelegramClient
from telethon.tl import functions, types

BOT = os.environ["BOT_USERNAME"]
PAUSE = 3.5
results: list[bool] = []


def check(name: str, cond, extra: str = "") -> None:
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name, extra)


def picture(color: str, name: str) -> io.BytesIO:
    img = Image.new("RGB", (640, 480), color)
    ImageDraw.Draw(img).ellipse((200, 120, 440, 360), fill="#000000")
    buf = io.BytesIO()
    img.save(buf, "JPEG")
    buf.name = name
    buf.seek(0)
    return buf


def api(base: str, path: str, init: str, body=None):
    req = u.Request(base + path, data=None if body is None else json.dumps(body).encode(),
                    method="GET" if body is None else "POST",
                    headers={"X-Init-Data": init, "Content-Type": "application/json", "User-Agent": "e2e"})
    return json.load(u.urlopen(req, timeout=20))


async def new_msgs(c, bot, after: int, want=lambda m: True, timeout: float = 20):
    for _ in range(int(timeout * 2)):
        got = [m for m in await c.get_messages(bot, limit=10) if m.id > after and not m.out and want(m)]
        if got:
            return got
        await asyncio.sleep(0.5)
    return []


async def main_with(c) -> None:
    bot = await c.get_entity(BOT)
    if os.getenv("FROM_STEP") == "7":
        return await app_part(c, bot)

    # 1. /start
    s = await c.send_message(bot, "/start")
    m = (await new_msgs(c, bot, s.id) or [None])[0]
    ce = sum(isinstance(x, types.MessageEntityCustomEmoji) for x in (m.entities or [])) if m else 0
    check("/start: баннер + приветствие", m and m.photo, f"премиум-эмодзи: {ce}")
    await asyncio.sleep(PAUSE)

    # 2. a small text note as a document
    note = io.BytesIO("Список дел на неделю:\n- купить продукты\n- позвонить маме\n".encode())
    note.name = "Заметки.txt"
    s = await c.send_file(bot, note, force_document=True)
    r = (await new_msgs(c, bot, s.id, lambda m: "Сохранено" in (m.raw_text or "")) or [None])[0]
    check("документ сохранён, есть «Отменить»", r and r.buttons and any("undo:" in (b.data or b"").decode()
          for row in r.buttons for b in row if hasattr(b, "data")), (r.raw_text or "").split("\n")[1] if r else "")
    note_reply = r
    await asyncio.sleep(PAUSE)

    # 3. a photo
    s = await c.send_file(bot, picture("#ffd731", "sun.jpg"))
    r = (await new_msgs(c, bot, s.id, lambda m: "Сохранено" in (m.raw_text or "")) or [None])[0]
    check("фото сохранено", r)
    await asyncio.sleep(PAUSE)

    # 4. an album of two photos -> one reply
    s = await c.send_file(bot, [picture("#55db9c", "mint.jpg"), picture("#e9ccff", "lav.jpg")])
    last_id = s[-1].id if isinstance(s, list) else s.id
    await asyncio.sleep(3)
    replies = await new_msgs(c, bot, last_id, lambda m: "Сохранено" in (m.raw_text or ""))
    check("альбом: один ответ на 2 фото", len(replies) == 1 and "2" in replies[0].raw_text,
          replies[0].raw_text.split("\n")[0] if replies else "")
    await asyncio.sleep(PAUSE)

    # 5. undo the note
    if note_reply:
        await note_reply.click(data=next(b.data for row in note_reply.buttons for b in row
                                         if hasattr(b, "data") and b.data and b.data.startswith(b"undo:")))
        await asyncio.sleep(2)
        edited = await c.get_messages(bot, ids=note_reply.id)
        check("«Отменить» убрал файл", "Убрал" in (edited.raw_text or ""))
    await asyncio.sleep(PAUSE)

    # 6. search by text and get the file back
    s = await c.send_message(bot, "фото")
    r = (await new_msgs(c, bot, s.id) or [None])[0]
    found = r and "Нашёл" in (r.raw_text or "")
    check("поиск по названию «фото»", found, (r.raw_text or "")[:50] if r else "")
    if found:
        await asyncio.sleep(2)
        await r.click(0)
        got = await new_msgs(c, bot, r.id, lambda m: m.photo is not None or m.document is not None)
        check("кнопка из поиска прислала файл", got)
    await asyncio.sleep(PAUSE)

    await app_part(c, bot)


async def app_part(c, bot) -> None:
    # 7. Mini App with real initData from Telegram
    menu = (await c(functions.users.GetFullUserRequest(bot))).full_user.bot_info.menu_button
    wv = await c(functions.messages.RequestWebViewRequest(peer=bot, bot=bot, platform="ios", url=menu.url,
                                                          from_bot_menu=True))
    init = urllib.parse.parse_qs(urllib.parse.urlparse(wv.url).fragment)["tgWebAppData"][0]
    base = wv.url.split("/app/")[0]
    me = api(base, "/api/me", init)
    n = sum(k["n"] for k in me["kinds"].values())
    check("Mini App принял initData, видит файлы", n == 3, f"файлов {n}, занято {me['quota']['used']} Б")
    first = me["recent"][0]
    share = api(base, f"/api/file/{first['id']}/share", init, {})
    check("ссылка для друга создана", share["share"] and share["share"].startswith(f"https://t.me/{bot.username}?start=s_"))
    await asyncio.sleep(PAUSE)

    # 8. open own share link (as a friend would) -> bot sends the file
    token = share["share"].split("start=")[1]
    s = await c.send_message(bot, f"/start {token}")
    got = await new_msgs(c, bot, s.id, lambda m: m.photo is not None or m.document is not None)
    check("по ссылке бот прислал файл", got, (got[0].raw_text or "").replace("\n", " ")[:60] if got else "")
    api(base, f"/api/file/{first['id']}/unshare", init, {})
    await asyncio.sleep(PAUSE)

    # 9. "send to chat" from the Mini App
    last = (await c.get_messages(bot, limit=1))[0].id
    api(base, f"/api/file/{first['id']}/send", init, {})
    got = await new_msgs(c, bot, last, lambda m: m.photo is not None or m.document is not None)
    check("«Отправить в чат» из Mini App", got)


async def run() -> None:
    c = TelegramClient(os.environ["ADMIN_SESSION"], int(os.environ["API_ID"]), os.environ["API_HASH"])
    await c.start()
    try:
        await main_with(c)
    finally:
        await c.disconnect()
    print(f"\n{sum(results)}/{len(results)} passed")


asyncio.run(run())
