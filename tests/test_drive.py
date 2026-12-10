"""Offline tests: quota, folders, sharing, isolation, initData, thumbnails and chat handlers.
Nothing here talks to Telegram.

    python -m unittest -v tests.test_drive
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os
import tempfile
import time
import unittest
from dataclasses import replace
from types import SimpleNamespace
from urllib.parse import urlencode

os.environ.setdefault("BOT_TOKEN", "123456:TEST")

from aiogram.types import Message  # noqa: E402
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from bot.config import GB, load_config  # noqa: E402
from bot.db import Database, DriveError, FileMeta  # noqa: E402
from bot.handlers import user as handlers  # noqa: E402
from bot.services import drive as drive_mod
from bot.services.drive import Drive, meta_from_message, new_recovery_key, normalize_key  # noqa: E402
from bot.webapp import build_app, check_init_data  # noqa: E402

TOKEN = "123456:TEST"
U1, U2 = 101, 202


def sign(token: str, user: dict) -> str:
    data = {"auth_date": str(int(time.time())), "query_id": "AAE", "user": json.dumps(user, separators=(",", ":"))}
    check = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    data["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(data)


class FakeBot:
    """Collects every API call; enough for aiogram objects bound with .as_(bot) and for Drive."""
    id = 1

    def __init__(self):
        self.calls: list = []

    async def __call__(self, method, request_timeout=None):
        self.calls.append(method)
        return SimpleNamespace(photo=None, message_id=len(self.calls))

    async def create_invoice_link(self, **kw):
        self.calls.append(("invoice", kw))
        return "https://t.me/$inv"

    async def send_message(self, chat_id, text, **kw):
        self.calls.append(("send_message", chat_id, text))
        return SimpleNamespace(message_id=1)

    def __getattr__(self, name):
        if name.startswith("send_"):
            async def send(chat_id, file_id, **kw):
                self.calls.append((name, chat_id, file_id, kw.get("caption")))
                return SimpleNamespace(message_id=1)
            return send
        raise AttributeError(name)


def meta(name="a.pdf", size=1000, kind="document") -> FileMeta:
    return FileMeta(kind, f"FILE_{name}", f"U_{name}", name, size, "application/pdf")


class Base(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.db = Database(os.path.join(tempfile.mkdtemp(), "d.db"))
        await self.db.connect()
        self.cfg = replace(load_config(), admin_ids=frozenset({999}), demo_payments=True, webapp_url="https://x",
                           free_gb=1)
        self.bot = FakeBot()
        self.drive = Drive(self.bot, self.db, self.cfg)
        for u in (U1, U2):
            await self.db.upsert_user(u, f"u{u}", f"User{u}")

    async def asyncTearDown(self):
        await self.db.close()


class QuotaTest(Base):
    async def test_quota_enforced_and_freed(self):
        await self.drive.save(U1, meta("big", GB - 10))
        with self.assertRaises(DriveError):
            await self.drive.save(U1, meta("more", 100))
        u = await self.db.get_user(U1)
        self.assertEqual(u["used_bytes"], GB - 10)
        f = (await self.db.search(U1))[0]
        self.assertTrue(await self.db.delete_file(U1, f["id"]))
        self.assertEqual((await self.db.get_user(U1))["used_bytes"], 0)

    async def test_concurrent_uploads_never_exceed_quota(self):
        res = await asyncio.gather(*(self.drive.save(U1, meta(f"f{i}", GB // 4)) for i in range(10)),
                                   return_exceptions=True)
        self.assertEqual(sum(not isinstance(r, Exception) for r in res), 4)
        self.assertLessEqual((await self.db.get_user(U1))["used_bytes"], GB)

    async def test_premium_raises_limit_and_extends(self):
        o = await self.drive.create_order(U1, "p1")
        await self.drive.demo_pay(U1, o["id"])
        u = await self.db.get_user(U1)
        self.assertEqual(self.drive.limit_bytes(u), 100 * GB)
        first = u["premium_until"]
        o2 = await self.drive.create_order(U1, "p1")
        self.assertTrue(await self.drive.apply(o2["id"], "x"))
        self.assertFalse(await self.drive.apply(o2["id"], "x"))           # applied exactly once
        self.assertEqual((await self.db.get_user(U1))["premium_until"], first + 30 * 86400)

    async def test_stars_checks(self):
        o = await self.drive.create_order(U1, "p3")
        payload = self.bot.calls[-1][1]["payload"]
        self.assertIsNone(await self.drive.stars_precheck(payload, U1, "XTR", 199))
        self.assertIsNotNone(await self.drive.stars_precheck(payload, U2, "XTR", 199))
        self.assertIsNotNone(await self.drive.stars_precheck(payload, U1, "XTR", 1))
        self.assertIsNotNone(await self.drive.stars_precheck(payload[:-2] + "zz", U1, "XTR", 199))
        self.assertTrue(await self.drive.stars_paid(payload, U1, "XTR", 199, "c1"))
        self.assertEqual(o["stars"], 199)


class FolderTest(Base):
    async def test_tree_and_delete_needs_exact_confirmation(self):
        a = await self.db.create_folder(U1, 0, "Работа")
        b = await self.db.create_folder(U1, a, "Отчёты")
        await self.db.set_upload_folder(U1, b)
        await self.drive.save(U1, meta("x.pdf", 500))
        await self.db.move_file(U1, (await self.drive.db.search(U1))[0]["id"], b)
        self.assertEqual([p["name"] for p in await self.db.folder_path(U1, b)], ["Работа", "Отчёты"])
        cnt = await self.db.folder_contents_count(U1, a)
        self.assertEqual((cnt["files"], cnt["folders"], cnt["bytes"]), (1, 1, 500))
        with self.assertRaises(DriveError):
            await self.db.delete_folder(U1, a, confirm_items=1)              # stale count → nothing deleted
        self.assertIsNotNone(await self.db.get_folder(U1, b))
        res = await self.db.delete_folder(U1, a, confirm_items=2)
        self.assertEqual(res["files"], 1)
        u = await self.db.get_user(U1)
        self.assertEqual((u["used_bytes"], u["upload_folder"]), (0, 0))

    async def test_names_and_limits(self):
        await self.db.create_folder(U1, 0, "Фото")
        with self.assertRaises(DriveError):
            await self.db.create_folder(U1, 0, "Фото")
        with self.assertRaises(DriveError):
            await self.db.create_folder(U1, 0, "   ")
        await self.db.create_folder(U2, 0, "Фото")                               # other user: fine
        parent = 0
        for i in range(8):
            parent = await self.db.create_folder(U1, parent, f"d{i}")
        with self.assertRaises(DriveError):
            await self.db.create_folder(U1, parent, "too deep")

    async def test_isolation(self):
        a = await self.db.create_folder(U1, 0, "Моё")
        await self.drive.save(U1, meta("secret.pdf"))
        fid = (await self.db.search(U1))[0]["id"]
        self.assertIsNone(await self.db.get_file(U2, fid))
        with self.assertRaises(DriveError):
            await self.db.rename_file(U2, fid, "hacked")
        self.assertFalse(await self.db.delete_file(U2, fid))
        with self.assertRaises(DriveError):
            await self.db.move_file(U2, fid, 0)
        with self.assertRaises(DriveError):
            await self.db.delete_folder(U2, a, 0)
        with self.assertRaises(DriveError):
            await self.db.set_upload_folder(U2, a)
        self.assertEqual(await self.db.search(U2, "secret"), [])

    async def test_search_cyrillic_case_insensitive(self):
        await self.drive.save(U1, meta("Договор Аренды.pdf"))
        self.assertEqual(len(await self.db.search(U1, "аренды")), 1)
        self.assertEqual(len(await self.db.search(U1, "ДОГОВОР")), 1)


class ShareTest(Base):
    async def test_share_revoke(self):
        await self.drive.save(U1, meta("doc.pdf"))
        fid = (await self.db.search(U1))[0]["id"]
        tok = await self.db.share_file(U1, fid)
        self.assertEqual(await self.db.share_file(U1, fid), tok)               # stable
        self.assertEqual((await self.db.by_share(tok))["id"], fid)
        await self.db.unshare_file(U1, fid)
        self.assertIsNone(await self.db.by_share(tok))
        with self.assertRaises(DriveError):
            await self.db.share_file(U2, fid)

    async def test_thumb_signature(self):
        url = self.drive.thumb_url(U1, 5)
        token = url.split("/t/")[1]
        self.assertEqual(self.drive.check_thumb(token), (U1, 5, False))
        bad = token.replace(f"{U1}.5.", f"{U2}.5.")
        self.assertIsNone(self.drive.check_thumb(bad))
        expired = self.drive.thumb_url(U1, 5, ttl=-10).split("/t/")[1]
        self.assertIsNone(self.drive.check_thumb(expired))


def msg(bot, **extra) -> Message:
    data = {"message_id": 7, "date": int(time.time()), "chat": {"id": U1, "type": "private"},
            "from": {"id": U1, "is_bot": False, "first_name": "User"}}
    data.update(extra)
    return Message.model_validate(data).as_(bot)


class HandlerTest(Base):
    async def test_meta_extraction(self):
        m = msg(self.bot, photo=[{"file_id": "s", "file_unique_id": "us", "width": 90, "height": 90, "file_size": 1},
                                 {"file_id": "m", "file_unique_id": "um", "width": 320, "height": 320, "file_size": 9},
                                 {"file_id": "b", "file_unique_id": "ub", "width": 1280, "height": 1280, "file_size": 99}])
        mt = meta_from_message(m)
        self.assertEqual((mt.kind, mt.file_id, mt.thumb_id, mt.preview_id, mt.size), ("photo", "b", "m", "b", 99))
        d = meta_from_message(msg(self.bot, document={"file_id": "d", "file_unique_id": "ud", "file_name": "x.zip",
                                                      "file_size": 5}))
        self.assertEqual((d.kind, d.name), ("document", "x.zip"))
        self.assertIsNone(meta_from_message(msg(self.bot, text="hi")))

    async def test_upload_reply_and_undo(self):
        m = msg(self.bot, document={"file_id": "d", "file_unique_id": "ud", "file_name": "report.pdf", "file_size": 2048})
        await handlers.upload(m, self.db, self.cfg, self.drive)
        sent = self.bot.calls[-1]
        self.assertEqual(type(sent).__name__, "SendMessage")
        self.assertIn("report.pdf", sent.text)
        self.assertIn("undo:", sent.reply_markup.inline_keyboard[0][1].callback_data)
        self.assertEqual((await self.db.get_user(U1))["used_bytes"], 2048)

    async def test_over_quota_reply(self):
        m = msg(self.bot, document={"file_id": "d", "file_unique_id": "ud", "file_name": "huge.iso",
                                    "file_size": 2 * GB})
        await handlers.upload(m, self.db, self.cfg, self.drive)
        self.assertIn("Не хватает места", self.bot.calls[-1].text)
        self.assertEqual(await self.db.search(U1), [])

    async def test_album_gets_one_reply(self):
        handlers.ALBUM_WAIT = 0.6
        for i in range(3):
            m = msg(self.bot, message_id=10 + i, media_group_id="G1",
                    photo=[{"file_id": f"p{i}", "file_unique_id": f"u{i}", "width": 800, "height": 800, "file_size": 10}])
            await handlers.upload(m, self.db, self.cfg, self.drive)
        await asyncio.sleep(1.5)
        replies = [c for c in self.bot.calls if type(c).__name__ == "SendMessage"]
        self.assertEqual(len(replies), 1)
        self.assertIn("Сохранено файлов: 3", replies[0].text)

    async def test_shared_link_flow(self):
        await self.drive.save(U1, meta("plan.pdf", 300))
        fid = (await self.db.search(U1))[0]["id"]
        tok = await self.db.share_file(U1, fid)
        viewer = msg(self.bot, chat={"id": U2, "type": "private"}, **{"from": {"id": U2, "is_bot": False, "first_name": "B"}},
                     text=f"/start s_{tok}")
        await handlers.open_shared(viewer, tok, self.db, self.drive)
        self.assertEqual(self.bot.calls[-1][:3], ("send_document", U2, "FILE_plan.pdf"))
        self.assertEqual((await self.db.by_share(tok))["share_views"], 1)


class RecoveryTest(Base):
    async def test_key_format_and_normalization(self):
        k = new_recovery_key()
        self.assertRegex(k, r"^BD(-[0-9A-HJKMNP-TV-Z]{5}){6}$")
        n = normalize_key(k)
        self.assertEqual(normalize_key(k.lower().replace("-", " ")), n)
        self.assertEqual(normalize_key(" " + k.replace("0", "O").replace("1", "I") + " "), n)
        self.assertIsNone(normalize_key(k[:-1]))
        self.assertIsNone(normalize_key("hello"))

    async def test_only_hash_is_stored_and_rotation_kills_old_key(self):
        k1 = await self.drive.create_recovery_key(U1)
        u = await self.db.get_user(U1)
        self.assertNotIn(normalize_key(k1), json.dumps(dict(u)))
        self.assertEqual(u["recovery_hint"], k1[-5:])
        k2 = await self.drive.create_recovery_key(U1)
        with self.assertRaises(DriveError):
            await self.drive.restore_preview(U2, k1)
        self.assertEqual((await self.drive.restore_preview(U2, k2))["files"], 0)

    async def test_restore_moves_everything_once(self):
        f = await self.db.create_folder(U1, 0, "Работа")
        await self.db.set_upload_folder(U1, f)
        await self.drive.save(U1, meta("a.pdf", 100))
        await self.db.set_upload_folder(U1, 0)
        await self.drive.save(U1, meta("b.pdf", 50))
        o = await self.drive.create_order(U1, "p1")
        await self.drive.demo_pay(U1, o["id"])
        tok = await self.db.share_file(U1, (await self.db.search(U1, "a.pdf"))[0]["id"])
        key = await self.drive.create_recovery_key(U1)
        prev = await self.drive.restore_preview(U2, key)
        self.assertEqual((prev["files"], prev["folders"], prev["bytes"], prev["payments"]), (2, 1, 150, 1))
        res = await self.drive.restore(U2, key)
        self.assertIsNone(res["into"])                                   # U2 was empty: no extra folder
        self.assertEqual(len(await self.db.search(U2)), 2)
        self.assertEqual(await self.db.search(U1), [])
        u1, u2 = await self.db.get_user(U1), await self.db.get_user(U2)
        self.assertEqual((u1["used_bytes"], u1["premium_until"], u1["recovery_hash"]), (0, 0, None))
        self.assertEqual(u2["used_bytes"], 150)
        self.assertGreater(u2["premium_until"], 0)
        self.assertEqual(u2["upload_folder"], 0)
        self.assertEqual((await self.db.by_share(tok))["user_id"], U2)   # share links keep working
        self.assertEqual(len(await self.db.payments(U2)), 1)
        # the old account got a heads-up, the used key is dead, a fresh one works for U2
        self.assertTrue(any(c[0] == "send_message" and c[1] == U1 and "перенесены" in c[2] for c in self.bot.calls
                            if isinstance(c, tuple)))
        with self.assertRaises(DriveError):
            await self.drive.restore(U2, key)
        self.assertTrue(normalize_key(res["key"]))

    async def test_restore_into_busy_account_uses_separate_folder(self):
        await self.db.create_folder(U1, 0, "Фото")
        await self.drive.save(U1, meta("old.pdf", 10))
        await self.db.create_folder(U2, 0, "Фото")                        # same name on the new account
        await self.drive.save(U2, meta("mine.pdf", 10))
        key = await self.drive.create_recovery_key(U1)
        res = await self.drive.restore(U2, key)
        self.assertTrue(res["into"]["name"].startswith("Восстановлено"))
        root = [r["name"] for r in await self.db.subfolders(U2, 0)]
        self.assertEqual(sorted(root), sorted(["Фото", res["into"]["name"]]))
        inside = await self.db.subfolders(U2, res["into"]["id"])
        self.assertEqual([r["name"] for r in inside], ["Фото"])
        self.assertEqual([f["name"] for f in await self.db.files_in(U2, res["into"]["id"])], ["old.pdf"])
        self.assertEqual((await self.db.get_user(U2))["used_bytes"], 20)

    async def test_own_key_and_rate_limit(self):
        key = await self.drive.create_recovery_key(U1)
        with self.assertRaises(DriveError):
            await self.drive.restore_preview(U1, key)                      # own key
        for _ in range(drive_mod.RESTORE_TRIES):
            with self.assertRaises(DriveError):
                await self.drive.restore_preview(U2, new_recovery_key())
        with self.assertRaises(DriveError) as cm:
            await self.drive.restore_preview(U2, key)                      # even the right key is blocked now
        self.assertIn("попыток", str(cm.exception))


class ApiTest(Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.client = TestClient(TestServer(build_app(self.db, self.drive, TOKEN, 3600, "drive_bot")))
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()
        await super().asyncTearDown()

    def h(self, uid):
        return {"X-Init-Data": sign(TOKEN, {"id": uid, "first_name": "T"})}

    async def test_auth(self):
        self.assertEqual((await self.client.get("/api/me")).status, 401)
        self.assertEqual((await self.client.get("/api/me", headers={"X-Init-Data": sign("1:X", {"id": U1})})).status, 401)
        self.assertIsNone(check_init_data(sign(TOKEN, {"id": 5}), TOKEN, -1))

    async def test_flow_and_isolation(self):
        r = await self.client.post("/api/folders", json={"parent": 0, "name": "Проекты"}, headers=self.h(U1))
        folder = (await r.json())["id"]
        await self.drive.save(U1, meta("a.pdf", 10))
        fid = (await self.db.search(U1))[0]["id"]
        r = await self.client.post(f"/api/file/{fid}/move", json={"folder": folder}, headers=self.h(U1))
        self.assertEqual((await r.json())["folder_id"], folder)
        data = await (await self.client.get(f"/api/folder/{folder}", headers=self.h(U1))).json()
        self.assertEqual([f["name"] for f in data["files"]], ["a.pdf"])
        share = await (await self.client.post(f"/api/file/{fid}/share", headers=self.h(U1))).json()
        self.assertTrue(share["share"].startswith("https://t.me/drive_bot?start=s_"))
        # U2 can't see or touch any of it
        self.assertEqual((await self.client.get(f"/api/folder/{folder}", headers=self.h(U2))).status, 400)
        self.assertEqual((await self.client.get(f"/api/file/{fid}", headers=self.h(U2))).status, 400)
        for act in ("rename", "delete", "share", "send", "star"):
            self.assertEqual((await self.client.post(f"/api/file/{fid}/{act}", json={"name": "x"},
                                                     headers=self.h(U2))).status, 400, act)
        self.assertEqual((await (await self.client.get("/api/files?q=a", headers=self.h(U2))).json())["files"], [])
        # folder delete demands the exact count
        cnt = await (await self.client.get(f"/api/folders/{folder}/count", headers=self.h(U1))).json()
        self.assertEqual((await self.client.post(f"/api/folders/{folder}/delete", json={"confirm": 0},
                                                 headers=self.h(U1))).status, 400)
        r = await self.client.post(f"/api/folders/{folder}/delete", json={"confirm": cnt["files"] + cnt["folders"]},
                                   headers=self.h(U1))
        self.assertEqual(r.status, 200)
        self.assertEqual(await self.db.search(U1), [])

    async def test_recovery_api(self):
        r = await (await self.client.post("/api/recovery", headers=self.h(U1))).json()
        me = await (await self.client.get("/api/me", headers=self.h(U1))).json()
        self.assertEqual(me["recovery"]["hint"], r["key"][-5:])
        self.assertNotIn("key", me["recovery"])
        p = await self.client.post("/api/restore/preview", json={"key": r["key"]}, headers=self.h(U2))
        self.assertEqual(p.status, 200)
        bad = await self.client.post("/api/restore", json={"key": "BD-00000"}, headers=self.h(U2))
        self.assertEqual(bad.status, 400)
        ok = await (await self.client.post("/api/restore", json={"key": r["key"]}, headers=self.h(U2))).json()
        self.assertIn("key", ok)

    async def test_thumb_route_rejects_forged(self):
        self.assertEqual((await self.client.get("/t/101.1.0.9999999999.deadbeef")).status, 403)

    async def test_static(self):
        r = await self.client.get("/app/")
        self.assertIn("telegram-web-app.js", await r.text())
        self.assertEqual((await self.client.get("/app/static/../../bot/config.py")).status, 404)


if __name__ == "__main__":
    unittest.main()
