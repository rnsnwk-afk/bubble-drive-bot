from __future__ import annotations

import asyncio
import contextlib
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand, MenuButtonWebApp, WebAppInfo
from aiohttp import web

from bot.config import load_config
from bot.db import Database
from bot.handlers import user
from bot.services.drive import Drive
from bot.ui import PremiumFallbackMiddleware
from bot.webapp import build_app


async def jobs(db: Database, ttl_min: int) -> None:
    while True:
        try:
            await db.expire_orders(ttl_min)
        except Exception:
            logging.exception("jobs tick failed")
        await asyncio.sleep(60)


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_config()
    db = Database(cfg.db_path)
    bot = Bot(cfg.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    bot.session.middleware(PremiumFallbackMiddleware())
    runner: web.AppRunner | None = None
    task: asyncio.Task | None = None
    try:
        await db.connect()
        me = await bot.get_me()
        drive = Drive(bot, db, cfg)
        runner = web.AppRunner(build_app(db, drive, cfg.bot_token, cfg.init_data_ttl, me.username))
        await runner.setup()
        await web.TCPSite(runner, cfg.webapp_host, cfg.webapp_port).start()
        logging.info("Mini App on http://%s:%s/app/ · public: %s", cfg.webapp_host, cfg.webapp_port,
                     cfg.webapp_url or "— (set WEBAPP_URL)")
        dp = Dispatcher()
        dp["db"], dp["cfg"], dp["drive"] = db, cfg, drive
        dp.include_router(user.router)
        await bot.set_my_commands([BotCommand(command="start", description="Открыть облако"),
                                    BotCommand(command="restore", description="Восстановить доступ по ключу")])
        if cfg.webapp_url:
            await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(
                text="Drive", web_app=WebAppInfo(url=f"{cfg.webapp_url}/app/")))
        if cfg.demo_payments:
            logging.warning("DEMO_PAYMENTS=1: demo payment is ON. Never use this in production!")
        task = asyncio.create_task(jobs(db, cfg.order_ttl_min))
        logging.info("Bot @%s started", me.username)
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        if task:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        if runner:
            await runner.cleanup()
        await db.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
