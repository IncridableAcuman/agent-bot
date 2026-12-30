import os
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _bool(name: str, default: str = "1") -> bool:
    return os.getenv(name, default).strip() in ("1", "true", "yes", "on")


BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_IDS = {int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x}
TZ = ZoneInfo(os.getenv("TIMEZONE", "Asia/Tashkent"))

AI_ENABLED = _bool("AI_ENABLED")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
AI_MODEL = os.getenv("AI_MODEL", "openai/gpt-oss-120b")
AI_EFFORT = os.getenv("AI_EFFORT", "low")

BUSINESS_REPLY = _bool("BUSINESS_REPLY")
OWNER_ACTIVE_MINUTES = int(os.getenv("OWNER_ACTIVE_MINUTES", "15"))

MOD_DELETE_LINKS = _bool("MOD_DELETE_LINKS")
MOD_DELETE_FORWARDS = _bool("MOD_DELETE_FORWARDS")
MOD_DELETE_SERVICE_MSGS = _bool("MOD_DELETE_SERVICE_MSGS")
WARN_LIMIT = int(os.getenv("WARN_LIMIT", "3"))
MUTE_MINUTES = int(os.getenv("MUTE_MINUTES", "1440"))
WELCOME_TEXT = os.getenv("WELCOME_TEXT", "Xush kelibsiz, {name}!")

CONTENT_DIR = BASE_DIR / "content"
DB_PATH = BASE_DIR / "data" / "bot.db"


def read_content(name: str) -> str:
    path = CONTENT_DIR / name
    if not path.exists():
        return ""
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".txt":  # '#' bilan boshlangan qatorlar — izoh
        text = "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#"))
    return text.strip()
