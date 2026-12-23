"""Settings. Uses this project's .env first, then the Glass Gemini .env files if they are next to it."""

import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT / ".env"
# load_dotenv never overwrites a value that is already set, so the first file wins.
_glass = ROOT.parent / "smooth-criminal"
for _p in (ENV_PATH, *((_glass / ".env", ROOT.parent / ".env") if _glass.is_dir() else ())):
    if _p.exists():
        load_dotenv(_p)

DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "meetings.db"
NOTES_DIR = ROOT / "meetings"
CONTEXT_PATH = ROOT / "context.md"

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
# Claude gives the answers. Gemini only turns sound into text, because Claude cannot take sound.
ENGINES = ("claude", "off")
ENGINE = os.getenv("MEETING_ANSWER", "claude").strip().lower()
if ENGINE == "gemini":  # only if you ask for it in .env
    ENGINES = ("gemini", *ENGINES)
elif ENGINE not in ENGINES:
    ENGINE = "claude"
AUDIO = os.getenv("MEETING_AUDIO", "both").strip().lower()
ANSWER_MINE = os.getenv("MEETING_ANSWER_MINE", "1").strip() != "0"
OPACITY = min(max(float(os.getenv("GLASS_OPACITY", "0.78")), 0.05), 1.0)

IS_WIN = sys.platform == "win32"

THEM, ME = "Them", "You"


def load_context() -> str:
    """Your own notes from context.md, without the HTML comment."""
    try:
        text = CONTEXT_PATH.read_text(encoding="utf-8")
    except OSError:
        return ""
    return re.sub(r"<!--.*?-->", "", text, flags=re.S).strip()[:24_000]


def load_words() -> str:
    """Names and terms from the "Words:" line of context.md. They help Gemini spell them."""
    found = re.search(r"^Words:(.+)$", load_context(), flags=re.M)
    return found[1].strip() if found else ""
