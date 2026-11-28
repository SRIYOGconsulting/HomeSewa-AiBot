"""All tunable settings in one place. Change a number here, never inside the logic."""
import os
from pathlib import Path

from dotenv import load_dotenv

# ---------- paths ----------
ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data"
FAQ_FILES = ["faq.json", "policies.json"]    # loaded together as one FAQ pool

load_dotenv(ROOT_DIR / ".env")               # reads the .env file if there is one; real environment variables win

# ---------- general ----------
DEBUG = os.getenv("CHATBOT_DEBUG", "0") == "1"                      # print scores for every query
USE_LLM_EXTRACTOR = os.getenv("USE_LLM_EXTRACTOR", "0") == "1"      # switched on in the LLM step

# ---------- retriever: FAQ matching ----------
RETRIEVER_MODEL = "all-MiniLM-L6-v2"
RETRIEVER_THRESHOLD = 0.22          # minimum combined score to accept an FAQ match
RETRIEVER_KEYWORD_WEIGHT = 0.15     # weight of the IDF keyword-overlap bonus
RETRIEVER_OOS_MARGIN = 0.05         # FAQ match must beat the closest off-topic anchor by this much
RETRIEVER_W_QUESTION = 0.5          # weight of similarity to the FAQ question
RETRIEVER_W_ANSWER = 0.5            # weight of similarity to the FAQ answer
RETRIEVER_USE_BRAND_NORM = True     # replace "HomeSewa" with "your company" before encoding
RETRIEVER_KEYWORD_TRUST = None      # e.g. 0.6 skips the off-topic guard when keyword overlap is that high

# ---------- router ----------
ROUTER_SERVICE_THRESHOLD = 0.45
ROUTER_ALIAS_BONUS = 0.20
ROUTER_MARGIN_ALIAS = 0.10
ROUTER_MARGIN_EMBED = 0.17
ROUTER_SVC_OOS_MARGIN = 0.05
ROUTER_OOD_MIN = 0.45
ROUTER_FAQ_OK = 0.50

# ---------- booking: slot extractor ----------
EXTRACTOR_MIN_SCORE = 0.45          # weaker than this: no service
EXTRACTOR_OOD_MIN = 0.45            # out-of-scope guard, same idea as the router
EXTRACTOR_OOS_MARGIN = 0.05
EXTRACTOR_MARGIN = 0.06             # two services closer than this: ask the customer

# ---------- booking: sessions ----------
SESSION_TTL_SECONDS = int(os.getenv("SESSION_TTL_SECONDS", "1800"))   # 30 minutes idle
MAX_SESSIONS = int(os.getenv("MAX_SESSIONS", "5000"))
SESSION_PURGE_INTERVAL = 60.0       # seconds between cleanups of expired sessions

# ---------- typo correction ----------
TYPO_MIN_LEN = 5                    # don't touch short words
TYPO_MIN_SIM = 0.80                 # 1 edit for 5-9 letters, 2 edits for 10+ letters

# ---------- API ----------
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:5173").split(",")
                if o.strip()]                                       # websites allowed to call the API
RATE_LIMIT = os.getenv("RATE_LIMIT", "30/minute")                   # per IP address
MAX_MESSAGE_CHARS = int(os.getenv("MAX_MESSAGE_CHARS", "500"))
LOG_DIR = Path(os.getenv("LOG_DIR", str(ROOT_DIR / "logs")))
LOG_RETENTION_DAYS = int(os.getenv("LOG_RETENTION_DAYS", "90"))
LOG_TEXT = os.getenv("LOG_TEXT", "0") == "1"                        # keep (masked) message text in the logs

# ---------- booking log: which bookings were prepared through the chatbot ----------
BOOKING_LOG_CONTACT = os.getenv("BOOKING_LOG_CONTACT", "1") == "1"   # keep the customer's name and phone in it
BOOKING_LOG_RETENTION_DAYS = int(os.getenv("BOOKING_LOG_RETENTION_DAYS", "365"))
BOOKING_API_KEY = os.getenv("BOOKING_API_KEY", "")                    # secret the website's server sends; empty = off

# ---------- voice (speech to text) ----------
VOICE_MODEL = os.getenv("VOICE_MODEL", "small.en")                   # tiny.en, base.en or small.en: bigger is more accurate but slower
VOICE_BEAM_SIZE = int(os.getenv("VOICE_BEAM_SIZE", "5"))
VOICE_MAX_SECONDS = int(os.getenv("VOICE_MAX_SECONDS", "30"))        # longest recording accepted
VOICE_MAX_BYTES = int(os.getenv("VOICE_MAX_BYTES", str(5 * 1024 * 1024)))   # largest file accepted (5 MB)
VOICE_MAX_CONCURRENT = int(os.getenv("VOICE_MAX_CONCURRENT", "2"))   # recordings processed at the same time
VOICE_QUEUE_SECONDS = float(os.getenv("VOICE_QUEUE_SECONDS", "5"))   # how long a recording waits for a free place
VOICE_CPU_THREADS = int(os.getenv("VOICE_CPU_THREADS", "0"))         # 0 = automatic

VOICE_RATE_PER_MINUTE = int(os.getenv("VOICE_RATE_PER_MINUTE", "10"))