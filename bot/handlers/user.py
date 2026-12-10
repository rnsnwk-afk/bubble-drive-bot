from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import CallbackQuery, FSInputFile, Message, PreCheckoutQuery

from bot import keyboards as kb
from bot import texts
from bot.config import Config
from bot.db import Database, DriveError, FileMeta
from bot.services.drive import Drive, meta_from_message
from bot.services.tg import tg_call

log = logging.getLogger(__name__)
router = Router(name="user")
router.message.filter(F.chat.type == "private")
BANNER = Path(__file__).resolve().parent.parent / "assets" / "welcome.png"
_banner: tuple[float, str] | None = None   # (file mtime, Telegram file_id): a new banner file is re-uploaded
ALBUM_WAIT = 1.2           # seconds of quiet before an album gets one summary reply
_albums: dict[tuple[int, str], dict] = {}


async def _user(message_or_cb, db: Database):
    u = message_or_cb.from_user
    return await db.upsert_user(u.id, u.username, u.first_name)


# ---- /start, shared links ------------------------------------------------------------------------
@router.message(CommandStart())
async def start(message: Message, command: CommandObject, db: Database, cfg: Config, drive: Drive) -> None:
    user = await _user(message, db)
    arg = command.args or ""
    if arg.startswith("s_"):
        return await open_shared(message, arg[2:], db, drive)
    markup = kb.open_app(cfg.webapp_url)
    text = texts.welcome(cfg, message.from_user.first_name or "друг", drive.quota(user))
    if not markup:
        await message.answer(text + "\n\n" + texts.NO_WEBAPP)
        return
    global _banner
    if BANNER.exists():
        mtime = BANNER.stat().st_mtime
        cached = _banner[1] if _banner and _banner[0] == mtime else None
        try:
            sent = await message.answer_photo(cached or FSInputFile(BANNER), caption=text, reply_markup=markup)
            _banner = (mtime, sent.photo[-1].file_id)
            return
        except TelegramBadRequest:
            _banner = None
    await message.answer(text, reply_markup=markup)


async def open_shared(message: Message, token: str, db: Database, drive: Drive) -> None:
    f = await db.by_share(token[:32])
    if not f:
        await message.answer(texts.SHARE_GONE)
        return
    owner = await db.get_user(f["user_id"])
    mine = f["user_id"] == message.from_user.id
    if not mine:
        await db.count_share_view(f["id"])
    try:
        await drive.send_to_chat(message.chat.id, f, texts.shared_caption(owner["first_name"] or "Пользователь", f["name"]),
                                 None if mine else kb.shared(token))
    except DriveError as e:
        await message.answer(str(e))


@router.callback_query(F.data.startswith("save:"))
async def save_shared(cb: CallbackQuery, db: Database, drive: Drive) -> None:
    await _user(cb, db)
    f = await db.by_share(cb.data[5:][:32])
    if not f:
        await cb.answer("Ссылка больше не работает", show_alert=True)
        return
    meta = FileMeta(f["kind"], f["file_id"], f["file_unique_id"], f["name"], f["size"], f["mime"], f["thumb_id"],
                    f["preview_id"], f["duration"], f["width"], f["height"])
    try:
        await drive.save(cb.from_user.id, meta)
    except DriveError:
        await cb.answer("Не хватает места в облаке", show_alert=True)
        return
    user = await db.get_user(cb.from_user.id)
    await cb.answer(f"Сохранено в «{await drive.folder_name(user['user_id'], user['upload_folder'])}»")
    await tg_call(lambda: cb.message.edit_reply_markup(reply_markup=None), "drop save button")


# ---- uploads ------------------------------------------------------------------------------------
@router.message(F.photo | F.video | F.document | F.audio | F.voice | F.video_note | F.animation)
async def upload(message: Message, db: Database, cfg: Config, drive: Drive) -> None:
    await _user(message, db)
    meta = meta_from_message(message)
    if not meta:
        return
    uid = message.from_user.id
    try:
        fid = await drive.save(uid, meta)
    except DriveError:
        user = await db.get_user(uid)
        await message.reply(texts.over_quota(drive.quota(user), meta.name), reply_markup=kb.premium(cfg.webapp_url))
        return
    if not message.media_group_id:
        user = await db.get_user(uid)
        await message.reply(texts.saved([(meta.name, meta.size, meta.kind)],
                                        await drive.folder_name(uid, user["upload_folder"]), drive.quota(user)),
                            reply_markup=kb.saved(cfg.webapp_url, fid))
        return
    # album: collect all parts, answer once
    key = (uid, message.media_group_id)
    album = _albums.setdefault(key, {"items": [], "task": None, "first": message})
    album["items"].append((meta.name, meta.size, meta.kind))
    if album["task"]:
        album["task"].cancel()
    album["task"] = asyncio.create_task(_album_reply(key, db, cfg, drive))


async def _album_reply(key: tuple[int, str], db: Database, cfg: Config, drive: Drive) -> None:
    try:
        await asyncio.sleep(ALBUM_WAIT)
    except asyncio.CancelledError:
        return
    album = _albums.pop(key, None)
    if not album:
        return
    user = await db.get_user(key[0])
    folder = await drive.folder_name(key[0], user["upload_folder"])
    await tg_call(lambda: album["first"].reply(texts.saved(album["items"], folder, drive.quota(user)),
                                               reply_markup=kb.open_app(cfg.webapp_url, "Открыть")), "album reply")


@router.callback_query(F.data.startswith("undo:"))
async def undo(cb: CallbackQuery, db: Database) -> None:
    try:
        fid = int(cb.data[5:])
    except ValueError:
        return
    f = await db.get_file(cb.from_user.id, fid)
    if not f or not await db.delete_file(cb.from_user.id, fid):
        await cb.answer("Файл уже удалён")
        return
    await cb.answer("Удалено")
    await tg_call(lambda: cb.message.edit_text(texts.undone(f["name"])), "undo edit")


# ---- search & get --------------------------------------------------------------------------------
@router.message(F.text & ~F.text.startswith("/"))
async def search(message: Message, db: Database, cfg: Config) -> None:
    await _user(message, db)
    q = message.text.strip()[:64]
    found = await db.search(message.from_user.id, q, limit=8)
    await message.answer(texts.search(q, len(found)), reply_markup=kb.results(found, cfg.webapp_url) if found else None)


@router.callback_query(F.data.startswith("get:"))
async def get_file(cb: CallbackQuery, db: Database, drive: Drive) -> None:
    try:
        f = await db.get_file(cb.from_user.id, int(cb.data[4:]), raw=True)
    except ValueError:
        return
    if not f:
        await cb.answer("Файл не найден", show_alert=True)
        return
    try:
        await drive.send_to_chat(cb.message.chat.id, f, texts.h(f["name"]))
        await cb.answer()
    except DriveError as e:
        await cb.answer(str(e))


# ---- payments & service commands ------------------------------------------------------------------
@router.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery, drive: Drive) -> None:
    err = await drive.stars_precheck(q.invoice_payload, q.from_user.id, q.currency, q.total_amount)
    await q.answer(ok=err is None, error_message=err)


@router.message(F.successful_payment)
async def paid(message: Message, drive: Drive) -> None:
    p = message.successful_payment
    await drive.stars_paid(p.invoice_payload, message.from_user.id, p.currency, p.total_amount,
                           p.telegram_payment_charge_id)


@router.message(Command("restore"))
async def restore_cmd(message: Message, db: Database, cfg: Config) -> None:
    await _user(message, db)
    await message.answer(texts.RESTORE_HELP, reply_markup=kb.open_app(cfg.webapp_url, "Восстановить по ключу",
                                                                       "?open=restore"))


@router.message(Command("admin"))
async def admin(message: Message, db: Database, cfg: Config) -> None:
    if message.from_user.id not in cfg.admin_ids:
        return
    await message.answer(texts.admin(await db.stats(), cfg))


@router.message(Command("paysupport"))
async def paysupport(message: Message, cfg: Config) -> None:
    who = f"@{cfg.support_username}" if cfg.support_username else "администратору бота"
    await message.answer(f"По вопросам оплаты Premium и возвратов напиши {who} и укажи дату платежа.")
