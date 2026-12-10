"""Render the Mini App screens to PNG in headless Chromium. No Telegram needed:
a temp DB is filled with sample folders/files and thumbnails are generated locally.

    python -m tests.preview OUT_DIR
"""
from __future__ import annotations

import asyncio
import io
import json
import os
import random
import sys
import tempfile

os.environ.setdefault("BOT_TOKEN", "123456:PREVIEW")
os.environ["DEMO_PAYMENTS"] = "1"

from aiohttp import web  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from bot.config import load_config  # noqa: E402
from bot.db import Database, FileMeta  # noqa: E402
from bot.services.drive import Drive  # noqa: E402
from bot.webapp import build_app  # noqa: E402
from tests.test_drive import sign  # noqa: E402

PORT = 8098
UID = 777
STUB = """
window.Telegram = { WebApp: {
  initData: %s, platform: 'ios', ready(){}, expand(){}, setHeaderColor(){}, setBackgroundColor(){}, close(){},
  disableVerticalSwipes(){}, openLink(u){ window.__opened = u }, openTelegramLink(u){ window.__opened = u },
  openInvoice(u, cb){ window.__invoice = u; cb('cancelled') },
  BackButton: { onClick(){}, show(){}, hide(){} },
  HapticFeedback: { impactOccurred(){}, notificationOccurred(){} } } };
"""
PALETTE = ["#f5f5f5", "#e5e5e5", "#d4d4d4", "#a3a3a3", "#737373", "#171717", "#ffffff"]


class NoBot:
    async def send_message(self, *a, **k):
        return None

    async def create_invoice_link(self, **k):
        return "https://t.me/$demo"


def fake_photo(seed: int) -> bytes:
    """Flat sticker-style picture in the palette (no gradients, as per design.md)."""
    rnd = random.Random(seed)
    img = Image.new("RGB", (320, 320), rnd.choice(PALETTE))
    d = ImageDraw.Draw(img)
    for _ in range(4):
        x, y, r = rnd.randint(0, 320), rnd.randint(0, 320), rnd.randint(40, 120)
        shape = rnd.choice(["ellipse", "rect"])
        box = (x - r, y - r, x + r, y + r)
        col = rnd.choice(PALETTE)
        (d.ellipse if shape == "ellipse" else d.rounded_rectangle)(box, fill=col, outline="#000", width=3,
                                                                    **({} if shape == "ellipse" else {"radius": 30}))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return buf.getvalue()


async def seed(db: Database, drive: Drive) -> None:
    await db.upsert_user(UID, "zari", "Зари")
    work = await db.create_folder(UID, 0, "Работа")
    trip = await db.create_folder(UID, 0, "Отпуск 2026")
    study = await db.create_folder(UID, 0, "Учёба")
    await db.create_folder(UID, 0, "Документы")
    await db.create_folder(UID, work, "Отчёты")
    files = [
        (0, FileMeta("photo", "p1", "up1", "Закат на море.jpg", 2_400_000, "image/jpeg", "t1", "t1", None, 1280, 960)),
        (0, FileMeta("document", "d1", "ud1", "Договор аренды.pdf", 845_000, "application/pdf")),
        (0, FileMeta("video", "v1", "uv1", "День рождения.mp4", 182_000_000, "video/mp4", "t2", None, 94, 1920, 1080)),
        (0, FileMeta("audio", "a1", "ua1", "Lo-fi — Ночной город.mp3", 7_800_000, "audio/mpeg", None, None, 214)),
        (0, FileMeta("voice", "vo1", "uvo1", "Голосовое 2026-12-08.ogg", 120_000, "audio/ogg", None, None, 37)),
        (work, FileMeta("document", "d2", "ud2", "Презентация Q4.pptx", 12_400_000, "application/vnd.ms-powerpoint")),
        (work, FileMeta("document", "d3", "ud3", "Бюджет 2027.xlsx", 380_000, "application/vnd.ms-excel")),
        (trip, FileMeta("photo", "p2", "up2", "Горы.jpg", 3_100_000, "image/jpeg", "t3", "t3", None, 1280, 960)),
        (trip, FileMeta("photo", "p3", "up3", "Пляж.jpg", 2_900_000, "image/jpeg", "t4", "t4", None, 1280, 960)),
        (trip, FileMeta("video", "v2", "uv2", "Катамаран.mp4", 96_000_000, "video/mp4", "t5", None, 41, 1920, 1080)),
        (study, FileMeta("document", "d4", "ud4", "Конспект лекций.pdf", 5_600_000, "application/pdf")),
        (0, FileMeta("photo", "p4", "up4", "Скриншот.png", 640_000, "image/png", "t6", "t6", None, 1170, 2532)),
    ]
    for folder, m in files:
        await db.set_upload_folder(UID, folder)
        await drive.save(UID, m)
    await db.set_upload_folder(UID, 0)
    first = (await db.search(UID, "Закат"))[0]["id"]
    await db.star_file(UID, first, True)
    await db.share_file(UID, (await db.search(UID, "Договор"))[0]["id"])
    await db.star_file(UID, (await db.search(UID, "Горы"))[0]["id"], True)


async def main(out: str) -> None:
    from playwright.async_api import async_playwright

    cfg = load_config()
    db = Database(os.path.join(tempfile.mkdtemp(), "p.db"))
    await db.connect()
    drive = Drive(NoBot(), db, cfg)

    async def local_thumb(user_id, file_id, big):          # no Telegram: draw a picture instead
        f = await db.get_file(user_id, file_id, raw=True)
        return (fake_photo(file_id), "image/jpeg") if f and (f["thumb_id"] or f["preview_id"]) else None
    drive.thumb_bytes = local_thumb
    await seed(db, drive)
    runner = web.AppRunner(build_app(db, drive, cfg.bot_token, 86400, "bubble_drive_bot"))
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", PORT).start()
    os.makedirs(out, exist_ok=True)
    init = sign(cfg.bot_token, {"id": UID, "first_name": "Зари", "username": "zari"})
    errors: list[str] = []
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch()
            page = await browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
            page.on("pageerror", lambda e: errors.append(str(e)))
            await page.route("https://telegram.org/js/telegram-web-app.js",
                             lambda r: r.fulfill(body=STUB % json.dumps(init), content_type="text/javascript"))
            await page.goto(f"http://127.0.0.1:{PORT}/app/")
            await page.wait_for_selector(".hero")
            await page.wait_for_timeout(1500)
            await page.screenshot(path=f"{out}/1_home.png", full_page=True)
            await page.click("[data-tab=files]")
            await page.wait_for_timeout(1200)
            await page.screenshot(path=f"{out}/2_files.png", full_page=True)
            await page.click(".folder >> text=Отпуск 2026")
            await page.wait_for_timeout(1200)
            await page.screenshot(path=f"{out}/3_folder.png", full_page=True)
            await page.click(".file >> nth=0")
            await page.wait_for_timeout(900)
            await page.screenshot(path=f"{out}/4_file_sheet.png")
            await page.click("[data-act=share]")
            await page.wait_for_timeout(700)
            await page.screenshot(path=f"{out}/5_share.png")
            await page.click("#sheetClose")
            await page.wait_for_timeout(500)
            await page.fill("#q", "дог")
            await page.wait_for_timeout(1000)
            await page.screenshot(path=f"{out}/6_search.png")
            await page.click("[data-tab=profile]")
            await page.wait_for_timeout(1200)
            await page.screenshot(path=f"{out}/7_profile.png", full_page=True)
            await browser.close()
    finally:
        await runner.cleanup()
        await db.close()
    print("JS errors:", errors or "none")
    print("screens saved to", out)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "preview"))
