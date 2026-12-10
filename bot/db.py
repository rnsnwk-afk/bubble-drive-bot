"""SQLite storage for the drive.

Files themselves live on Telegram's servers: we keep their `file_id` plus metadata.
Quota is enforced atomically (a conditional UPDATE in the same transaction as the INSERT),
every query is scoped by user_id, and recursive folder deletion only runs when the caller
confirms the exact number of items it is about to remove.
"""
from __future__ import annotations

import asyncio
import secrets
import time
from dataclasses import dataclass

import aiosqlite

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id        INTEGER PRIMARY KEY,
    username       TEXT,
    first_name     TEXT,
    created_at     INTEGER NOT NULL,
    upload_folder  INTEGER NOT NULL DEFAULT 0,
    premium_until  INTEGER NOT NULL DEFAULT 0,
    premium_gb     INTEGER NOT NULL DEFAULT 0,
    used_bytes     INTEGER NOT NULL DEFAULT 0,
    recovery_hash  TEXT UNIQUE,
    recovery_hint  TEXT,
    recovery_at    INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS folders (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    parent_id   INTEGER NOT NULL DEFAULT 0,
    name        TEXT NOT NULL,
    created_at  INTEGER NOT NULL,
    UNIQUE (user_id, parent_id, name)
);
CREATE TABLE IF NOT EXISTS files (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER NOT NULL,
    folder_id       INTEGER NOT NULL DEFAULT 0,
    kind            TEXT NOT NULL,
    file_id         TEXT NOT NULL,
    file_unique_id  TEXT NOT NULL,
    name            TEXT NOT NULL,
    name_lc         TEXT NOT NULL,
    size            INTEGER NOT NULL DEFAULT 0,
    mime            TEXT,
    thumb_id        TEXT,
    preview_id      TEXT,
    duration        INTEGER,
    width           INTEGER,
    height          INTEGER,
    starred         INTEGER NOT NULL DEFAULT 0,
    created_at      INTEGER NOT NULL,
    share_token     TEXT UNIQUE,
    share_views     INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS files_folder ON files(user_id, folder_id);
CREATE INDEX IF NOT EXISTS files_recent ON files(user_id, created_at);
CREATE TABLE IF NOT EXISTS orders (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    plan_id     TEXT NOT NULL,
    days        INTEGER NOT NULL,
    gb          INTEGER NOT NULL,
    stars       INTEGER NOT NULL,
    token       TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'pending',
    charge_id   TEXT,
    created_at  INTEGER NOT NULL,
    paid_at     INTEGER
);
"""

MAX_FOLDERS = 500
MAX_DEPTH = 8
FILE_COLS = ("id, folder_id, kind, name, size, mime, duration, width, height, starred, created_at, "
             "share_token, share_views, thumb_id IS NOT NULL AS has_thumb, preview_id IS NOT NULL AS has_preview")


def now() -> int:
    return int(time.time())


class DriveError(Exception):
    """User-facing error (message is shown as is)."""


@dataclass
class FileMeta:
    kind: str
    file_id: str
    file_unique_id: str
    name: str
    size: int
    mime: str | None = None
    thumb_id: str | None = None
    preview_id: str | None = None
    duration: int | None = None
    width: int | None = None
    height: int | None = None


def clean_name(name: str, limit: int = 120) -> str:
    name = " ".join(str(name or "").replace("/", "∕").split())[:limit]
    if not name:
        raise DriveError("Название не может быть пустым")
    return name


class Database:
    def __init__(self, path: str) -> None:
        self.path = path
        self.conn: aiosqlite.Connection | None = None
        self.lock = asyncio.Lock()

    async def connect(self) -> None:
        self.conn = await aiosqlite.connect(self.path, isolation_level=None)
        self.conn.row_factory = aiosqlite.Row
        await self.conn.execute("PRAGMA journal_mode=WAL")
        await self.conn.executescript(SCHEMA)
        await self._migrate()

    async def _migrate(self) -> None:
        cols = {r[1] for r in await (await self.conn.execute("PRAGMA table_info(users)")).fetchall()}
        for name, ddl in (("recovery_hash", "TEXT"), ("recovery_hint", "TEXT"),
                          ("recovery_at", "INTEGER NOT NULL DEFAULT 0")):
            if name not in cols:
                await self.conn.execute(f"ALTER TABLE users ADD COLUMN {name} {ddl}")
        await self.conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS users_recovery ON users(recovery_hash)")

    async def close(self) -> None:
        if self.conn:
            await self.conn.close()
            self.conn = None

    async def _exec(self, sql: str, args: tuple = ()):
        async with self.lock:
            return await self.conn.execute(sql, args)

    async def _all(self, sql: str, args: tuple = ()):
        async with self.lock:
            return list(await (await self.conn.execute(sql, args)).fetchall())

    async def _one(self, sql: str, args: tuple = ()):
        async with self.lock:
            return await (await self.conn.execute(sql, args)).fetchone()

    async def _tx(self, fn):
        """Run fn(conn) inside BEGIN IMMEDIATE ... COMMIT under the shared lock."""
        async with self.lock:
            await self.conn.execute("BEGIN IMMEDIATE")
            try:
                result = await fn(self.conn)
            except BaseException:
                await self.conn.execute("ROLLBACK")
                raise
            await self.conn.execute("COMMIT")
            return result

    # ---- users ------------------------------------------------------------------------
    async def upsert_user(self, user_id: int, username: str | None, first_name: str | None):
        await self._exec(
            "INSERT INTO users (user_id, username, first_name, created_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET username = excluded.username, first_name = excluded.first_name",
            (user_id, username, first_name, now()))
        return await self.get_user(user_id)

    async def get_user(self, user_id: int):
        return await self._one("SELECT * FROM users WHERE user_id = ?", (user_id,))

    async def set_upload_folder(self, user_id: int, folder_id: int) -> None:
        if folder_id and not await self.get_folder(user_id, folder_id):
            raise DriveError("Папка не найдена")
        await self._exec("UPDATE users SET upload_folder = ? WHERE user_id = ?", (folder_id, user_id))

    # ---- files ---------------------------------------------------------------------------
    async def add_file(self, user_id: int, folder_id: int, m: FileMeta, limit_bytes: int) -> int | None:
        """Insert a file if it fits into the quota. Returns the new id, or None when over quota."""
        async def fn(c):
            fid = folder_id
            if fid:
                row = await (await c.execute("SELECT 1 FROM folders WHERE id = ? AND user_id = ?",
                                             (fid, user_id))).fetchone()
                fid = fid if row else 0
            cur = await c.execute("UPDATE users SET used_bytes = used_bytes + ? WHERE user_id = ? "
                                  "AND used_bytes + ? <= ?", (m.size, user_id, m.size, limit_bytes))
            if not cur.rowcount:
                return None
            cur = await c.execute(
                "INSERT INTO files (user_id, folder_id, kind, file_id, file_unique_id, name, name_lc, size, mime, "
                "thumb_id, preview_id, duration, width, height, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (user_id, fid, m.kind, m.file_id, m.file_unique_id, m.name, m.name.casefold(), m.size, m.mime,
                 m.thumb_id, m.preview_id, m.duration, m.width, m.height, now()))
            return cur.lastrowid
        return await self._tx(fn)

    async def get_file(self, user_id: int, file_id: int, raw: bool = False):
        cols = "*" if raw else FILE_COLS
        return await self._one(f"SELECT {cols} FROM files WHERE id = ? AND user_id = ?", (file_id, user_id))

    async def files_in(self, user_id: int, folder_id: int, sort: str = "date"):
        order = {"name": "name_lc ASC", "size": "size DESC", "date": "created_at DESC, id DESC"}.get(sort, "created_at DESC")
        return await self._all(f"SELECT {FILE_COLS} FROM files WHERE user_id = ? AND folder_id = ? ORDER BY {order}",
                               (user_id, folder_id))

    async def search(self, user_id: int, q: str = "", kinds: tuple[str, ...] = (), starred: bool = False,
                     limit: int = 100):
        sql, args = f"SELECT {FILE_COLS} FROM files WHERE user_id = ?", [user_id]
        if q:
            sql += " AND instr(name_lc, ?) > 0"
            args.append(q.casefold()[:64])
        if kinds:
            sql += f" AND kind IN ({','.join('?' * len(kinds))})"
            args.extend(kinds)
        if starred:
            sql += " AND starred = 1"
        sql += " ORDER BY created_at DESC, id DESC LIMIT ?"
        args.append(limit)
        return await self._all(sql, tuple(args))

    async def kinds(self, user_id: int):
        return await self._all("SELECT kind, COUNT(*) AS n, COALESCE(SUM(size), 0) AS bytes FROM files "
                               "WHERE user_id = ? GROUP BY kind", (user_id,))

    async def rename_file(self, user_id: int, file_id: int, name: str) -> None:
        name = clean_name(name)
        cur = await self._exec("UPDATE files SET name = ?, name_lc = ? WHERE id = ? AND user_id = ?",
                               (name, name.casefold(), file_id, user_id))
        if not cur.rowcount:
            raise DriveError("Файл не найден")

    async def move_file(self, user_id: int, file_id: int, folder_id: int) -> None:
        if folder_id and not await self.get_folder(user_id, folder_id):
            raise DriveError("Папка не найдена")
        cur = await self._exec("UPDATE files SET folder_id = ? WHERE id = ? AND user_id = ?",
                               (folder_id, file_id, user_id))
        if not cur.rowcount:
            raise DriveError("Файл не найден")

    async def star_file(self, user_id: int, file_id: int, on: bool) -> None:
        cur = await self._exec("UPDATE files SET starred = ? WHERE id = ? AND user_id = ?", (int(on), file_id, user_id))
        if not cur.rowcount:
            raise DriveError("Файл не найден")

    async def delete_file(self, user_id: int, file_id: int) -> bool:
        async def fn(c):
            row = await (await c.execute("SELECT size FROM files WHERE id = ? AND user_id = ?",
                                         (file_id, user_id))).fetchone()
            if not row:
                return False
            await c.execute("DELETE FROM files WHERE id = ? AND user_id = ?", (file_id, user_id))
            await c.execute("UPDATE users SET used_bytes = MAX(0, used_bytes - ?) WHERE user_id = ?",
                            (row["size"], user_id))
            return True
        return await self._tx(fn)

    # ---- sharing -----------------------------------------------------------------------------
    async def share_file(self, user_id: int, file_id: int) -> str:
        f = await self.get_file(user_id, file_id)
        if not f:
            raise DriveError("Файл не найден")
        if f["share_token"]:
            return f["share_token"]
        token = secrets.token_urlsafe(12)
        await self._exec("UPDATE files SET share_token = ? WHERE id = ? AND user_id = ? AND share_token IS NULL",
                         (token, file_id, user_id))
        return (await self.get_file(user_id, file_id))["share_token"]

    async def unshare_file(self, user_id: int, file_id: int) -> None:
        await self._exec("UPDATE files SET share_token = NULL, share_views = 0 WHERE id = ? AND user_id = ?",
                         (file_id, user_id))

    async def by_share(self, token: str):
        return await self._one("SELECT * FROM files WHERE share_token = ?", (token,))

    async def count_share_view(self, file_id: int) -> None:
        await self._exec("UPDATE files SET share_views = share_views + 1 WHERE id = ?", (file_id,))

    # ---- folders -------------------------------------------------------------------------------
    async def get_folder(self, user_id: int, folder_id: int):
        return await self._one("SELECT * FROM folders WHERE id = ? AND user_id = ?", (folder_id, user_id))

    async def folder_path(self, user_id: int, folder_id: int) -> list:
        """Breadcrumbs from the root to folder_id (inclusive)."""
        rows = await self._all(
            "WITH RECURSIVE up(id, parent_id, name, depth) AS ("
            " SELECT id, parent_id, name, 0 FROM folders WHERE id = ? AND user_id = ?"
            " UNION ALL SELECT f.id, f.parent_id, f.name, up.depth + 1 FROM folders f JOIN up ON f.id = up.parent_id"
            " WHERE f.user_id = ? AND up.depth < 32)"
            " SELECT id, name FROM up ORDER BY depth DESC", (folder_id, user_id, user_id))
        return [dict(r) for r in rows]

    async def subfolders(self, user_id: int, parent_id: int):
        return await self._all(
            "SELECT f.id, f.name, f.created_at,"
            " (SELECT COUNT(*) FROM files x WHERE x.user_id = f.user_id AND x.folder_id = f.id) AS files,"
            " (SELECT COUNT(*) FROM folders y WHERE y.user_id = f.user_id AND y.parent_id = f.id) AS folders"
            " FROM folders f WHERE f.user_id = ? AND f.parent_id = ? ORDER BY f.name COLLATE NOCASE",
            (user_id, parent_id))

    async def all_folders(self, user_id: int):
        return await self._all("SELECT id, parent_id, name FROM folders WHERE user_id = ? ORDER BY name COLLATE NOCASE",
                               (user_id,))

    async def create_folder(self, user_id: int, parent_id: int, name: str) -> int:
        name = clean_name(name, 64)
        if parent_id:
            if not await self.get_folder(user_id, parent_id):
                raise DriveError("Папка не найдена")
            if len(await self.folder_path(user_id, parent_id)) >= MAX_DEPTH:
                raise DriveError(f"Можно вложить не больше {MAX_DEPTH} папок")
        n = (await self._one("SELECT COUNT(*) AS n FROM folders WHERE user_id = ?", (user_id,)))["n"]
        if n >= MAX_FOLDERS:
            raise DriveError(f"Не больше {MAX_FOLDERS} папок")
        try:
            cur = await self._exec("INSERT INTO folders (user_id, parent_id, name, created_at) VALUES (?, ?, ?, ?)",
                                   (user_id, parent_id, name, now()))
        except aiosqlite.IntegrityError:
            raise DriveError("Папка с таким названием уже есть") from None
        return cur.lastrowid

    async def rename_folder(self, user_id: int, folder_id: int, name: str) -> None:
        name = clean_name(name, 64)
        try:
            cur = await self._exec("UPDATE folders SET name = ? WHERE id = ? AND user_id = ?", (name, folder_id, user_id))
        except aiosqlite.IntegrityError:
            raise DriveError("Папка с таким названием уже есть") from None
        if not cur.rowcount:
            raise DriveError("Папка не найдена")

    _SUBTREE = ("WITH RECURSIVE sub(id) AS (SELECT id FROM folders WHERE id = ? AND user_id = ?"
                " UNION SELECT f.id FROM folders f JOIN sub ON f.parent_id = sub.id WHERE f.user_id = ?) ")

    async def folder_contents_count(self, user_id: int, folder_id: int) -> dict:
        row = await self._one(
            self._SUBTREE + "SELECT (SELECT COUNT(*) FROM sub) - 1 AS folders,"
            " (SELECT COUNT(*) FROM files WHERE user_id = ? AND folder_id IN (SELECT id FROM sub)) AS files,"
            " (SELECT COALESCE(SUM(size), 0) FROM files WHERE user_id = ? AND folder_id IN (SELECT id FROM sub)) AS bytes",
            (folder_id, user_id, user_id, user_id, user_id))
        return dict(row)

    async def delete_folder(self, user_id: int, folder_id: int, confirm_items: int) -> dict:
        """Deletes a folder with everything inside — only if confirm_items equals the real number of
        files + subfolders (protects against deleting more than the user saw)."""
        async def fn(c):
            exists = await (await c.execute("SELECT 1 FROM folders WHERE id = ? AND user_id = ?",
                                            (folder_id, user_id))).fetchone()
            if not exists:
                raise DriveError("Папка не найдена")
            ids = [r[0] for r in await (await c.execute(self._SUBTREE + "SELECT id FROM sub",
                                                        (folder_id, user_id, user_id))).fetchall()]
            marks = ",".join("?" * len(ids))
            files = await (await c.execute(
                f"SELECT COUNT(*) AS n, COALESCE(SUM(size), 0) AS b FROM files WHERE user_id = ? AND folder_id IN ({marks})",
                (user_id, *ids))).fetchone()
            total = files["n"] + len(ids) - 1
            if total != confirm_items:
                raise DriveError("Содержимое папки изменилось, проверь и подтверди ещё раз")
            await c.execute(f"DELETE FROM files WHERE user_id = ? AND folder_id IN ({marks})", (user_id, *ids))
            await c.execute(f"DELETE FROM folders WHERE user_id = ? AND id IN ({marks})", (user_id, *ids))
            await c.execute("UPDATE users SET used_bytes = MAX(0, used_bytes - ?),"
                            f" upload_folder = CASE WHEN upload_folder IN ({marks}) THEN 0 ELSE upload_folder END"
                            " WHERE user_id = ?", (files["b"], *ids, user_id))
            return {"files": files["n"], "folders": len(ids), "bytes": files["b"]}
        return await self._tx(fn)

    # ---- recovery key ---------------------------------------------------------------------------
    async def set_recovery(self, user_id: int, key_hash: str, hint: str) -> None:
        await self._exec("UPDATE users SET recovery_hash = ?, recovery_hint = ?, recovery_at = ? WHERE user_id = ?",
                         (key_hash, hint, now(), user_id))

    async def by_recovery(self, key_hash: str):
        return await self._one("SELECT * FROM users WHERE recovery_hash = ?", (key_hash,))

    async def account_summary(self, user_id: int) -> dict:
        row = await self._one(
            "SELECT (SELECT COUNT(*) FROM files WHERE user_id = ?) AS files,"
            " (SELECT COUNT(*) FROM folders WHERE user_id = ?) AS folders,"
            " (SELECT COALESCE(SUM(size), 0) FROM files WHERE user_id = ?) AS bytes,"
            " (SELECT COUNT(*) FROM orders WHERE user_id = ? AND status = 'paid') AS payments",
            (user_id, user_id, user_id, user_id))
        return dict(row)

    async def transfer_account(self, old_id: int, new_id: int, key_hash: str, new_hash: str, new_hint: str,
                               container: str) -> dict:
        """Moves everything from old_id to new_id in ONE transaction, but only if key_hash still belongs to
        old_id (so a key can't be used twice). The old key dies, new_id gets a fresh one."""
        async def fn(c):
            old = await (await c.execute("SELECT * FROM users WHERE user_id = ? AND recovery_hash = ?",
                                         (old_id, key_hash))).fetchone()
            if not old:
                raise DriveError("Ключ не найден или уже использован")
            new = await (await c.execute("SELECT * FROM users WHERE user_id = ?", (new_id,))).fetchone()
            busy = await (await c.execute(
                "SELECT EXISTS(SELECT 1 FROM files WHERE user_id = ?) OR EXISTS(SELECT 1 FROM folders WHERE user_id = ?)",
                (new_id, new_id))).fetchone()
            moved_into = None
            if busy[0]:
                # the new account already has data: put everything restored into its own folder
                name, n = container, 1
                while await (await c.execute("SELECT 1 FROM folders WHERE user_id = ? AND parent_id = 0 AND name = ?",
                                             (new_id, name))).fetchone():
                    n += 1
                    name = f"{container} ({n})"
                cur = await c.execute("INSERT INTO folders (user_id, parent_id, name, created_at) VALUES (?, 0, ?, ?)",
                                      (new_id, name, now()))
                moved_into = {"id": cur.lastrowid, "name": name}
                await c.execute("UPDATE folders SET parent_id = ? WHERE user_id = ? AND parent_id = 0",
                                (cur.lastrowid, old_id))
                await c.execute("UPDATE files SET folder_id = ? WHERE user_id = ? AND folder_id = 0",
                                (cur.lastrowid, old_id))
            stats = await (await c.execute(
                "SELECT (SELECT COUNT(*) FROM files WHERE user_id = ?) AS files,"
                " (SELECT COUNT(*) FROM folders WHERE user_id = ?) AS folders", (old_id, old_id))).fetchone()
            await c.execute("UPDATE folders SET user_id = ? WHERE user_id = ?", (new_id, old_id))
            await c.execute("UPDATE files SET user_id = ? WHERE user_id = ?", (new_id, old_id))
            await c.execute("UPDATE orders SET user_id = ? WHERE user_id = ?", (new_id, old_id))
            t = now()
            old_prem = old["premium_until"] if old["premium_until"] > t else 0
            new_prem = new["premium_until"] if new["premium_until"] > t else 0
            await c.execute(
                "UPDATE users SET used_bytes = used_bytes + ?, premium_until = ?, premium_gb = ?,"
                " upload_folder = CASE WHEN ? THEN upload_folder ELSE ? END,"
                " recovery_hash = NULL WHERE user_id = ?",
                (old["used_bytes"], max(old_prem, new_prem),
                 max(old["premium_gb"] if old_prem else 0, new["premium_gb"] if new_prem else 0),
                 int(bool(busy[0])), old["upload_folder"], new_id))
            await c.execute("UPDATE users SET used_bytes = 0, premium_until = 0, premium_gb = 0, upload_folder = 0,"
                            " recovery_hash = NULL, recovery_hint = NULL, recovery_at = 0 WHERE user_id = ?", (old_id,))
            await c.execute("UPDATE users SET recovery_hash = ?, recovery_hint = ?, recovery_at = ? WHERE user_id = ?",
                            (new_hash, new_hint, t, new_id))
            return {"files": stats["files"], "folders": stats["folders"], "bytes": old["used_bytes"],
                    "premium_until": max(old_prem, new_prem), "into": moved_into}
        return await self._tx(fn)

    # ---- orders ------------------------------------------------------------------------------
    async def create_order(self, user_id: int, plan: dict) -> dict:
        token = secrets.token_hex(8)
        cur = await self._exec(
            "INSERT INTO orders (user_id, plan_id, days, gb, stars, token, created_at) VALUES (?,?,?,?,?,?,?)",
            (user_id, plan["id"], plan["days"], plan["gb"], plan["stars"], token, now()))
        return dict(await self._one("SELECT * FROM orders WHERE id = ?", (cur.lastrowid,)))

    async def get_order(self, oid: int):
        return await self._one("SELECT * FROM orders WHERE id = ?", (oid,))

    async def pay_and_apply(self, oid: int, charge_id: str) -> bool:
        """Mark paid AND extend Premium in one transaction, exactly once."""
        async def fn(c):
            o = await (await c.execute("SELECT * FROM orders WHERE id = ?", (oid,))).fetchone()
            if not o:
                return False
            cur = await c.execute("UPDATE orders SET status = 'paid', charge_id = ?, paid_at = ? "
                                  "WHERE id = ? AND status = 'pending'", (charge_id, now(), oid))
            if not cur.rowcount:
                return False
            await c.execute("UPDATE users SET premium_until = MAX(premium_until, ?) + ?, premium_gb = MAX("
                            "CASE WHEN premium_until > ? THEN premium_gb ELSE 0 END, ?) WHERE user_id = ?",
                            (now(), o["days"] * 86400, now(), o["gb"], o["user_id"]))
            return True
        return await self._tx(fn)

    async def expire_orders(self, ttl_min: int) -> None:
        await self._exec("UPDATE orders SET status = 'expired' WHERE status = 'pending' AND created_at < ?",
                         (now() - ttl_min * 60,))

    async def payments(self, user_id: int):
        return await self._all("SELECT id, plan_id, stars, paid_at FROM orders WHERE user_id = ? AND status = 'paid' "
                               "ORDER BY paid_at DESC LIMIT 20", (user_id,))

    async def stats(self) -> dict:
        row = await self._one(
            "SELECT (SELECT COUNT(*) FROM users) AS users, (SELECT COUNT(*) FROM files) AS files,"
            " (SELECT COALESCE(SUM(size), 0) FROM files) AS bytes,"
            " (SELECT COUNT(*) FROM users WHERE premium_until > ?) AS premium,"
            " (SELECT COALESCE(SUM(stars), 0) FROM orders WHERE status = 'paid' AND paid_at > ?) AS stars30",
            (now(), now() - 30 * 86400))
        return dict(row)
