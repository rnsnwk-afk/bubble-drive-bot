"""Drive logic shared by the chat handlers and the Mini App API."""
from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
import time
from collections import OrderedDict, defaultdict, deque
from typing import Any

from aiogram.types import LabeledPrice, Message

from bot import keyboards as kb
from bot import texts
from bot.config import GB, Config
from bot.db import Database, DriveError, FileMeta, now
from bot.services.tg import tg_call

log = logging.getLogger(__name__)
KINDS = ("photo", "video", "document", "audio", "voice", "video_note", "animation")

# Recovery keys: 30 Crockford-base32 chars = 150 random bits, shown as BD-XXXXX-XXXXX-XXXXX-XXXXX-XXXXX-XXXXX.
# Only the SHA-256 of the normalized key is stored (with this much entropy a slow KDF isn't needed).
ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
KEY_LEN = 30
RESTORE_TRIES = 5            # per user per RESTORE_WINDOW seconds
RESTORE_WINDOW = 15 * 60


def new_recovery_key() -> str:
    raw = "".join(secrets.choice(ALPHABET) for _ in range(KEY_LEN))
    return "BD-" + "-".join(raw[i:i + 5] for i in range(0, KEY_LEN, 5))


def normalize_key(text: str) -> str | None:
    """Accepts any case, spaces/dashes, and the usual look-alikes (O→0, I/L→1). None if malformed."""
    t = str(text or "").upper().strip()
    if t.startswith("BD"):
        t = t[2:]
    t = "".join(ch for ch in t if ch.isalnum()).translate(str.maketrans("OIL", "011"))
    if len(t) != KEY_LEN or any(ch not in ALPHABET for ch in t):
        return None
    return t


def key_hash(normalized: str) -> str:
    return hashlib.sha256(("bubble-drive-recovery:" + normalized).encode()).hexdigest()


def meta_from_message(m: Message) -> FileMeta | None:
    """Extracts what we store from any media message (None if it carries no file)."""
    stamp = time.strftime("%Y-%m-%d_%H-%M-%S", time.localtime(m.date.timestamp() if m.date else time.time()))
    if m.photo:
        big = m.photo[-1]
        thumb = next((p for p in m.photo if p.width >= 320), big)
        preview = next((p for p in m.photo if p.width >= 800), big)
        return FileMeta("photo", big.file_id, big.file_unique_id, f"Фото {stamp}.jpg", big.file_size or 0,
                        "image/jpeg", thumb.file_id, preview.file_id, None, big.width, big.height)
    if m.video:
        v = m.video
        return FileMeta("video", v.file_id, v.file_unique_id, v.file_name or f"Видео {stamp}.mp4", v.file_size or 0,
                        v.mime_type, v.thumbnail and v.thumbnail.file_id, None, v.duration, v.width, v.height)
    if m.animation:
        a = m.animation
        return FileMeta("animation", a.file_id, a.file_unique_id, a.file_name or f"GIF {stamp}.mp4", a.file_size or 0,
                        a.mime_type, a.thumbnail and a.thumbnail.file_id, None, a.duration, a.width, a.height)
    if m.audio:
        a = m.audio
        title = " — ".join(x for x in (a.performer, a.title) if x)
        return FileMeta("audio", a.file_id, a.file_unique_id, a.file_name or (f"{title}.mp3" if title else f"Аудио {stamp}.mp3"),
                        a.file_size or 0, a.mime_type, a.thumbnail and a.thumbnail.file_id, None, a.duration)
    if m.voice:
        v = m.voice
        return FileMeta("voice", v.file_id, v.file_unique_id, f"Голосовое {stamp}.ogg", v.file_size or 0, v.mime_type,
                        None, None, v.duration)
    if m.video_note:
        v = m.video_note
        return FileMeta("video_note", v.file_id, v.file_unique_id, f"Кружок {stamp}.mp4", v.file_size or 0, "video/mp4",
                        v.thumbnail and v.thumbnail.file_id, None, v.duration, v.length, v.length)
    if m.document:
        d = m.document
        is_img = (d.mime_type or "").startswith("image/")
        return FileMeta("document", d.file_id, d.file_unique_id, d.file_name or f"Файл {stamp}", d.file_size or 0,
                        d.mime_type, d.thumbnail and d.thumbnail.file_id,
                        d.file_id if is_img and (d.file_size or 0) <= 8 * 1024 * 1024 else None)
    return None


class Drive:
    def __init__(self, bot: Any, db: Database, cfg: Config) -> None:
        self.bot, self.db, self.cfg = bot, db, cfg
        self._secret = hashlib.sha256(b"thumbs:" + cfg.bot_token.encode()).digest()
        self._thumbs: OrderedDict[str, tuple[bytes, str]] = OrderedDict()
        self._last_send: dict[int, float] = {}
        self._tries: dict[int, deque] = defaultdict(deque)

    # ---- quota ------------------------------------------------------------------------
    def limit_bytes(self, user: Any) -> int:
        if user["premium_until"] > now():
            return max(user["premium_gb"], self.cfg.free_gb) * GB
        return self.cfg.free_gb * GB

    def quota(self, user: Any) -> dict:
        return {"used": user["used_bytes"], "limit": self.limit_bytes(user),
                "premium_until": user["premium_until"] if user["premium_until"] > now() else 0}

    # ---- saving --------------------------------------------------------------------------
    async def save(self, user_id: int, meta: FileMeta) -> int:
        user = await self.db.get_user(user_id)
        fid = await self.db.add_file(user_id, user["upload_folder"], meta, self.limit_bytes(user))
        if fid is None:
            raise DriveError("quota")
        return fid

    async def folder_name(self, user_id: int, folder_id: int) -> str:
        if not folder_id:
            return "Мой диск"
        f = await self.db.get_folder(user_id, folder_id)
        return f["name"] if f else "Мой диск"

    # ---- sending back to chat (works for any size: Telegram re-sends by file_id) --------------
    async def send_to_chat(self, chat_id: int, f: Any, caption: str | None = None, markup=None) -> bool:
        last = self._last_send.get(chat_id, 0)
        if time.monotonic() - last < 1.5:
            raise DriveError("Не так быстро: подожди секунду")
        self._last_send[chat_id] = time.monotonic()
        method = {"photo": self.bot.send_photo, "video": self.bot.send_video, "audio": self.bot.send_audio,
                  "voice": self.bot.send_voice, "animation": self.bot.send_animation,
                  "video_note": self.bot.send_video_note}.get(f["kind"], self.bot.send_document)
        kwargs: dict[str, Any] = {"reply_markup": markup}
        if f["kind"] != "video_note":           # round videos can't carry a caption
            kwargs["caption"] = caption
        res = await tg_call(lambda: method(chat_id, f["file_id"], **kwargs), "send file")
        return res is not None

    # ---- thumbnails: signed, short-lived URLs (img tags can't send initData) -------------------
    def thumb_url(self, user_id: int, file_id: int, big: bool = False, ttl: int = 3600) -> str:
        exp = now() + ttl
        payload = f"{user_id}.{file_id}.{int(big)}.{exp}"
        sig = hmac.new(self._secret, payload.encode(), hashlib.sha256).hexdigest()[:32]
        return f"/t/{payload}.{sig}"

    def check_thumb(self, token: str) -> tuple[int, int, bool] | None:
        try:
            uid, fid, big, exp, sig = token.split(".")
            payload = f"{uid}.{fid}.{big}.{exp}"
            good = hmac.new(self._secret, payload.encode(), hashlib.sha256).hexdigest()[:32]
            if not hmac.compare_digest(good, sig) or int(exp) < now():
                return None
            return int(uid), int(fid), big == "1"
        except ValueError:
            return None

    async def thumb_bytes(self, user_id: int, file_id: int, big: bool) -> tuple[bytes, str] | None:
        f = await self.db.get_file(user_id, file_id, raw=True)
        tg_id = f and ((f["preview_id"] or f["thumb_id"]) if big else (f["thumb_id"] or f["preview_id"]))
        if not tg_id:
            return None
        if tg_id in self._thumbs:
            self._thumbs.move_to_end(tg_id)
            return self._thumbs[tg_id]
        info = await tg_call(lambda: self.bot.get_file(tg_id), "get thumb")
        if not info or not info.file_path or (info.file_size or 0) > 8 * 1024 * 1024:
            return None
        buf = await tg_call(lambda: self.bot.download_file(info.file_path), "download thumb")
        if not buf:
            return None
        data = buf.read()
        ctype = "image/webp" if info.file_path.endswith(".webp") else "image/png" if info.file_path.endswith(".png") \
            else "image/jpeg"
        self._thumbs[tg_id] = (data, ctype)
        while sum(len(v[0]) for v in self._thumbs.values()) > 64 * 1024 * 1024:
            self._thumbs.popitem(last=False)
        return data, ctype

    # ---- recovery key -------------------------------------------------------------------------------
    async def create_recovery_key(self, user_id: int) -> str:
        """New key for the account; the previous one stops working. The key itself is never stored."""
        key = new_recovery_key()
        await self.db.set_recovery(user_id, key_hash(normalize_key(key)), key[-5:])
        return key

    def _count_try(self, user_id: int) -> None:
        q = self._tries[user_id]
        t = time.monotonic()
        while q and t - q[0] > RESTORE_WINDOW:
            q.popleft()
        if len(q) >= RESTORE_TRIES:
            raise DriveError("Слишком много попыток. Подожди 15 минут и попробуй снова")
        q.append(t)

    async def _owner_of(self, user_id: int, key: str):
        self._count_try(user_id)
        norm = normalize_key(key)
        owner = await self.db.by_recovery(key_hash(norm)) if norm else None
        if not owner:
            raise DriveError("Ключ не подошёл. Проверь, что он введён полностью")
        if owner["user_id"] == user_id:
            raise DriveError("Это ключ от этого же аккаунта: восстанавливать нечего")
        return owner, key_hash(norm)

    async def restore_preview(self, user_id: int, key: str) -> dict:
        owner, _ = await self._owner_of(user_id, key)
        s = await self.db.account_summary(owner["user_id"])
        prem = owner["premium_until"] if owner["premium_until"] > now() else 0
        return {**s, "premium_until": prem, "created_at": owner["created_at"]}

    async def restore(self, user_id: int, key: str) -> dict:
        owner, h = await self._owner_of(user_id, key)
        fresh = new_recovery_key()
        res = await self.db.transfer_account(owner["user_id"], user_id, h, key_hash(normalize_key(fresh)),
                                             fresh[-5:], "Восстановлено " + time.strftime("%d.%m.%Y"))
        self._tries.pop(user_id, None)
        # tell the old account: if the key was stolen, the owner learns about it right away
        await tg_call(lambda: self.bot.send_message(owner["user_id"], texts.moved_away(res)), "restore notice")
        log.info("account %s restored into %s (%s files)", owner["user_id"], user_id, res["files"])
        return {**res, "key": fresh}

    # ---- premium (Telegram Stars) ----------------------------------------------------------------
    async def create_order(self, user_id: int, plan_id: str) -> dict:
        plan = self.cfg.plan(plan_id)
        if not plan:
            raise DriveError("Нет такого тарифа")
        o = await self.db.create_order(user_id, plan)
        out = {"id": o["id"], "stars": o["stars"], "demo": self.cfg.demo_payments}
        out["url"] = await self.bot.create_invoice_link(
            title=f"{self.cfg.brand} Premium · {plan['title']}"[:32],
            description=f"{plan['gb']} ГБ на {plan['days']} дн., файлы до 2 ГБ, ссылки без ограничений",
            payload=f"o:{o['id']}:{o['token']}", currency="XTR",
            prices=[LabeledPrice(label=plan["title"], amount=plan["stars"])])
        return out

    async def _order_from_payload(self, payload: str):
        try:
            _, oid, token = payload.split(":")
            o = await self.db.get_order(int(oid))
        except (ValueError, TypeError):
            return None
        return o if o and hmac.compare_digest(o["token"], token) else None

    async def stars_precheck(self, payload: str, user_id: int, currency: str, total: int) -> str | None:
        o = await self._order_from_payload(payload)
        if not o or o["user_id"] != user_id:
            return "Счёт не найден. Открой тарифы заново."
        if o["status"] != "pending":
            return "Этот счёт уже оплачен или устарел."
        if currency != "XTR" or total != o["stars"]:
            return "Сумма не совпадает. Открой тарифы заново."
        return None

    async def stars_paid(self, payload: str, user_id: int, currency: str, total: int, charge_id: str) -> bool:
        o = await self._order_from_payload(payload)
        if not o or o["user_id"] != user_id or currency != "XTR" or total != o["stars"]:
            for aid in self.cfg.admin_ids:
                await tg_call(lambda aid=aid: self.bot.send_message(
                    aid, texts.admin_unmatched(user_id, total, charge_id)), "alert")
            return False
        return await self.apply(o["id"], charge_id)

    async def demo_pay(self, user_id: int, oid: int) -> None:
        if not self.cfg.demo_payments:
            raise DriveError("Демо-оплата выключена")
        o = await self.db.get_order(oid)
        if not o or o["user_id"] != user_id or o["status"] != "pending":
            raise DriveError("Заказ не найден")
        await self.apply(oid, f"demo-{oid}")

    async def order_status(self, user_id: int, oid: int) -> str:
        o = await self.db.get_order(oid)
        if not o or o["user_id"] != user_id:
            raise DriveError("Заказ не найден")
        return o["status"]

    async def apply(self, oid: int, charge_id: str) -> bool:
        if not await self.db.pay_and_apply(oid, charge_id):
            return False
        o = await self.db.get_order(oid)
        user = await self.db.get_user(o["user_id"])
        await tg_call(lambda: self.bot.send_message(o["user_id"], texts.paid(o, user),
                                                    reply_markup=kb.open_app(self.cfg.webapp_url, "Открыть Drive")),
                      "paid notice")
        for aid in self.cfg.admin_ids:
            await tg_call(lambda aid=aid: self.bot.send_message(aid, texts.admin_sale(o, user)), "alert")
        return True
