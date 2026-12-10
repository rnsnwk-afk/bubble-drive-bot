"""HTTP side: the Mini App (static files), its JSON API and signed thumbnail URLs.

Every /api call carries Telegram's signed initData (header X-Init-Data); the user id is taken
only from it, and every DB query is scoped by that id. Thumbnails use short-lived HMAC-signed
URLs because <img> tags can't send headers.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import time
from collections import defaultdict, deque
from pathlib import Path
from urllib.parse import parse_qsl

from aiohttp import web

from bot.db import Database, DriveError
from bot.services.drive import KINDS, Drive

log = logging.getLogger(__name__)
STATIC = Path(__file__).resolve().parent.parent / "webapp"
WRITES_PER_MIN = 90
UID = web.RequestKey("uid", int)


def check_init_data(init_data: str, bot_token: str, max_age: int) -> dict | None:
    """Returns the Telegram user dict if initData is authentic and fresh."""
    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=True))
    except ValueError:
        return None
    received = pairs.pop("hash", None)
    if not received:
        return None
    check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, received):
        return None
    try:
        if time.time() - int(pairs.get("auth_date", "0")) > max_age:
            return None
        user = json.loads(pairs.get("user", "{}"))
    except ValueError:
        return None
    return user if isinstance(user, dict) and isinstance(user.get("id"), int) else None


def build_app(db: Database, drive: Drive, bot_token: str, max_age: int, bot_username: str = "") -> web.Application:
    writes: dict[int, deque] = defaultdict(deque)

    @web.middleware
    async def auth(request: web.Request, handler):
        if not request.path.startswith("/api/"):
            return await handler(request)
        user = check_init_data(request.headers.get("X-Init-Data", ""), bot_token, max_age)
        if not user:
            return web.json_response({"error": "unauthorized"}, status=401)
        request[UID] = user["id"]
        await db.upsert_user(user["id"], user.get("username"), user.get("first_name"))
        if request.method == "POST":
            q = writes[user["id"]]
            t = time.monotonic()
            while q and t - q[0] > 60:
                q.popleft()
            if len(q) >= WRITES_PER_MIN:
                return web.json_response({"error": "Слишком много действий, подожди минуту"}, status=429)
            q.append(t)
        try:
            return await handler(request)
        except DriveError as e:
            return web.json_response({"error": str(e)}, status=400)
        except (ValueError, KeyError):
            return web.json_response({"error": "Неверный запрос"}, status=400)

    @web.middleware
    async def security_headers(request: web.Request, handler):
        resp = await handler(request)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        if request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    async def body(request: web.Request) -> dict:
        try:
            data = await request.json()
            return data if isinstance(data, dict) else {}
        except ValueError:
            return {}

    def share_url(token: str | None) -> str | None:
        return f"https://t.me/{bot_username}?start=s_{token}" if token and bot_username else None

    def file_json(uid: int, f) -> dict:
        d = {k: f[k] for k in ("id", "folder_id", "kind", "name", "size", "mime", "duration", "width", "height",
                               "created_at", "share_views")}
        d["starred"] = bool(f["starred"])
        d["share"] = share_url(f["share_token"])
        d["thumb"] = drive.thumb_url(uid, f["id"]) if f["has_thumb"] or f["has_preview"] else None
        d["preview"] = drive.thumb_url(uid, f["id"], big=True) if f["has_preview"] else None
        return d

    def fid(request: web.Request) -> int:
        return int(request.match_info["id"])

    # ---- overview ----------------------------------------------------------------------------
    async def me(request: web.Request) -> web.Response:
        uid = request[UID]
        user = await db.get_user(uid)
        kinds = {k["kind"]: {"n": k["n"], "bytes": k["bytes"]} for k in await db.kinds(uid)}
        return web.json_response({
            "brand": drive.cfg.brand, "bot": bot_username, "support": drive.cfg.support_username,
            "user": {"id": uid, "name": user["first_name"] or "Профиль"},
            "quota": drive.quota(user), "free_gb": drive.cfg.free_gb, "plans": drive.cfg.plans,
            "demo": drive.cfg.demo_payments,
            "upload": {"id": user["upload_folder"], "name": await drive.folder_name(uid, user["upload_folder"])},
            "kinds": kinds,
            "recent": [file_json(uid, f) for f in await db.search(uid, limit=8)],
            "payments": [dict(p) for p in await db.payments(uid)],
            "recovery": {"hint": user["recovery_hint"], "at": user["recovery_at"]} if user["recovery_hash"] else None,
        })

    async def folder(request: web.Request) -> web.Response:
        uid, folder_id = request[UID], fid(request)
        if folder_id and not await db.get_folder(uid, folder_id):
            raise DriveError("Папка не найдена")
        sort = request.query.get("sort", "date")
        return web.json_response({
            "id": folder_id, "path": await db.folder_path(uid, folder_id) if folder_id else [],
            "folders": [dict(r) for r in await db.subfolders(uid, folder_id)],
            "files": [file_json(uid, f) for f in await db.files_in(uid, folder_id, sort)],
        })

    async def files(request: web.Request) -> web.Response:
        uid = request[UID]
        kinds = tuple(k for k in request.query.get("kind", "").split(",") if k)
        if any(k not in KINDS for k in kinds):
            raise DriveError("Неизвестный тип")
        rows = await db.search(uid, request.query.get("q", "").strip(), kinds, request.query.get("starred") == "1")
        return web.json_response({"files": [file_json(uid, f) for f in rows]})

    # ---- folders -----------------------------------------------------------------------------------
    async def all_folders(request: web.Request) -> web.Response:
        return web.json_response({"folders": [dict(r) for r in await db.all_folders(request[UID])]})

    async def create_folder(request: web.Request) -> web.Response:
        data = await body(request)
        new = await db.create_folder(request[UID], int(data.get("parent") or 0), str(data.get("name", "")))
        return web.json_response({"id": new})

    async def rename_folder(request: web.Request) -> web.Response:
        await db.rename_folder(request[UID], fid(request), str((await body(request)).get("name", "")))
        return web.json_response({"ok": True})

    async def count_folder(request: web.Request) -> web.Response:
        if not await db.get_folder(request[UID], fid(request)):
            raise DriveError("Папка не найдена")
        return web.json_response(await db.folder_contents_count(request[UID], fid(request)))

    async def delete_folder(request: web.Request) -> web.Response:
        confirm = int((await body(request)).get("confirm", -1))
        return web.json_response(await db.delete_folder(request[UID], fid(request), confirm))

    async def upload_folder(request: web.Request) -> web.Response:
        target = int((await body(request)).get("id") or 0)
        await db.set_upload_folder(request[UID], target)
        return web.json_response({"id": target, "name": await drive.folder_name(request[UID], target)})

    # ---- files ------------------------------------------------------------------------------------
    async def file_action(request: web.Request) -> web.Response:
        uid, file_id, action = request[UID], fid(request), request.match_info["action"]
        data = await body(request)
        if action == "rename":
            await db.rename_file(uid, file_id, str(data.get("name", "")))
        elif action == "move":
            await db.move_file(uid, file_id, int(data.get("folder") or 0))
        elif action == "star":
            await db.star_file(uid, file_id, bool(data.get("on")))
        elif action == "delete":
            if not await db.delete_file(uid, file_id):
                raise DriveError("Файл не найден")
            return web.json_response({"ok": True, "quota": drive.quota(await db.get_user(uid))})
        elif action == "share":
            await db.share_file(uid, file_id)
        elif action == "unshare":
            await db.unshare_file(uid, file_id)
        elif action == "send":
            f = await db.get_file(uid, file_id, raw=True)
            if not f:
                raise DriveError("Файл не найден")
            if not await drive.send_to_chat(uid, f, f["name"]):
                raise DriveError("Не получилось отправить. Открой чат с ботом и нажми «Старт»")
            return web.json_response({"ok": True})
        else:
            raise web.HTTPNotFound()
        f = await db.get_file(uid, file_id)
        if not f:
            raise DriveError("Файл не найден")
        return web.json_response(file_json(uid, f))

    async def one_file(request: web.Request) -> web.Response:
        f = await db.get_file(request[UID], fid(request))
        if not f:
            raise DriveError("Файл не найден")
        return web.json_response(file_json(request[UID], f))

    # ---- recovery key ------------------------------------------------------------------------------
    async def recovery_create(request: web.Request) -> web.Response:
        return web.json_response({"key": await drive.create_recovery_key(request[UID])})

    async def restore_preview(request: web.Request) -> web.Response:
        return web.json_response(await drive.restore_preview(request[UID], str((await body(request)).get("key", ""))))

    async def restore(request: web.Request) -> web.Response:
        return web.json_response(await drive.restore(request[UID], str((await body(request)).get("key", ""))))

    # ---- premium -----------------------------------------------------------------------------------
    async def order(request: web.Request) -> web.Response:
        return web.json_response(await drive.create_order(request[UID], str((await body(request)).get("plan", ""))))

    async def order_status(request: web.Request) -> web.Response:
        return web.json_response({"status": await drive.order_status(request[UID], fid(request))})

    async def demo_pay(request: web.Request) -> web.Response:
        await drive.demo_pay(request[UID], fid(request))
        return web.json_response({"status": "paid"})

    # ---- thumbnails ------------------------------------------------------------------------------------
    async def thumb(request: web.Request) -> web.Response:
        parsed = drive.check_thumb(request.match_info["token"])
        if not parsed:
            raise web.HTTPForbidden()
        got = await drive.thumb_bytes(*parsed)
        if not got:
            raise web.HTTPNotFound()
        return web.Response(body=got[0], content_type=got[1], headers={"Cache-Control": "private, max-age=3600"})

    async def index(request: web.Request) -> web.FileResponse:
        resp = web.FileResponse(STATIC / "index.html")
        resp.headers["Cache-Control"] = "no-cache"
        return resp

    app = web.Application(middlewares=[security_headers, auth], client_max_size=16 * 1024)
    r = app.router
    r.add_get("/api/me", me)
    r.add_get(r"/api/folder/{id:\d+}", folder)
    r.add_get("/api/files", files)
    r.add_get("/api/folders", all_folders)
    r.add_post("/api/folders", create_folder)
    r.add_post(r"/api/folders/{id:\d+}/rename", rename_folder)
    r.add_get(r"/api/folders/{id:\d+}/count", count_folder)
    r.add_post(r"/api/folders/{id:\d+}/delete", delete_folder)
    r.add_post("/api/upload-folder", upload_folder)
    r.add_post(r"/api/file/{id:\d+}/{action:[a-z]+}", file_action)
    r.add_get(r"/api/file/{id:\d+}", one_file)
    r.add_post("/api/recovery", recovery_create)
    r.add_post("/api/restore/preview", restore_preview)
    r.add_post("/api/restore", restore)
    r.add_post("/api/order", order)
    r.add_get(r"/api/order/{id:\d+}", order_status)
    r.add_post(r"/api/order/{id:\d+}/demo", demo_pay)
    r.add_get(r"/t/{token:[0-9a-f.]+}", thumb)
    r.add_get("/app/", index)
    async def root(request: web.Request) -> web.Response:
        raise web.HTTPFound("/app/")

    r.add_get("/", root)
    r.add_static("/app/static/", STATIC / "static", show_index=False)
    return app
