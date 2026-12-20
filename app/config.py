import os
from dotenv import load_dotenv

load_dotenv()
USER_BOT_TOKEN = os.getenv("USER_BOT_TOKEN", "")
PARTNER_BOT_TOKEN = os.getenv("PARTNER_BOT_TOKEN", "")
ADMIN_BOT_TOKEN = os.getenv("ADMIN_BOT_TOKEN", "")
COURIER_BOT_TOKEN = os.getenv("COURIER_BOT_TOKEN", "")
WEBAPP_URL = os.getenv("WEBAPP_URL", "").rstrip("/")
ADMIN_IDS = {int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip().isdigit()}


def _db_url(raw: str) -> str:
    """postgres:// va postgresql:// (Heroku/Render uslubi) manzillarini asyncpg drayveriga moslaydi."""
    raw = raw.strip()
    for old in ("postgres://", "postgresql://", "postgresql+psycopg2://"):
        if raw.startswith(old):
            return "postgresql+asyncpg://" + raw[len(old):]
    return raw


DATABASE_URL = _db_url(os.getenv("DATABASE_URL", "postgresql+asyncpg://gijduvon:gijduvon@localhost:5432/gijduvon"))
IS_POSTGRES = DATABASE_URL.startswith("postgresql")
SEED_DEMO = os.getenv("SEED_DEMO", "0") == "1"
DEV_MODE = os.getenv("DEV_MODE", "0") == "1"
# Reverse proxy (nginx / Cloudflare Tunnel) ortida ishlayotgan bo'lsa 1 qiling: mijoz IP'si proksi sarlavhasidan olinadi.
TRUST_PROXY = os.getenv("TRUST_PROXY", "0") == "1"
