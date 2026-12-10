from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

GB = 1024 ** 3

DEFAULT_PLANS = [
    {"id": "p1", "title": "Месяц", "days": 30, "stars": 75, "gb": 100},
    {"id": "p3", "title": "3 месяца", "days": 90, "stars": 199, "gb": 100, "badge": "−12%"},
    {"id": "p12", "title": "Год", "days": 365, "stars": 690, "gb": 100, "badge": "−23%"},
]


@dataclass(frozen=True)
class Config:
    bot_token: str
    db_path: str
    admin_ids: frozenset[int]
    brand: str
    support_username: str | None
    free_gb: int = 2
    plans: list[dict] = field(default_factory=list)
    # web app
    webapp_url: str = ""
    webapp_host: str = "127.0.0.1"
    webapp_port: int = 8089
    init_data_ttl: int = 86400
    # payments
    demo_payments: bool = False
    order_ttl_min: int = 20

    def plan(self, pid: str) -> dict | None:
        return next((p for p in self.plans if p["id"] == pid), None)


def load_config() -> Config:
    load_dotenv()
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("BOT_TOKEN не задан (см. .env.example)")
    plans_raw = os.getenv("PLANS_JSON", "").strip()
    return Config(
        bot_token=token,
        db_path=os.getenv("DB_PATH", "drive.db"),
        admin_ids=frozenset(int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x),
        brand=os.getenv("BRAND", "Bubble Drive"),
        support_username=(os.getenv("SUPPORT_USERNAME") or "").lstrip("@") or None,
        free_gb=int(os.getenv("FREE_GB", "2")),
        plans=json.loads(plans_raw) if plans_raw else DEFAULT_PLANS,
        webapp_url=os.getenv("WEBAPP_URL", "").rstrip("/"),
        webapp_host=os.getenv("WEBAPP_HOST", "127.0.0.1"),
        webapp_port=int(os.getenv("WEBAPP_PORT", "8089")),
        init_data_ttl=int(os.getenv("INIT_DATA_TTL", "86400")),
        demo_payments=os.getenv("DEMO_PAYMENTS", "0") == "1",
        order_ttl_min=int(os.getenv("ORDER_TTL_MIN", "20")),
    )
