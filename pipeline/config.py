"""Settings: file locations, model name, limits, API key."""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent.parent
CLAIMS_FILE = BASE / "claims.csv"
DOCS_DIR = BASE / "documents"
POLICY_FILE = BASE / "policy.md"
CACHE_DIR = BASE / "cache"
RESULTS_FILE = BASE / "results.csv"
KEY_FILE = BASE / "super-secret-api-key.txt"

MODEL = "gemini-flash-lite-latest"

# The free tier allows about 15 requests per minute and 500 per day.
SECONDS_BETWEEN_REQUESTS = 4.5
MAX_REQUESTS_PER_RUN = 450
REQUEST_TIMEOUT_SECONDS = 60

MAX_RETRIES = 5         # per request, for temporary errors such as 429 and 503
MAX_TURNS = 8           # model turns per claim before giving up (a normal claim takes 3)
MAX_FAILED_IN_A_ROW = 3  # stop the run after this many failed claims in a row


def load_api_key() -> str:
    """GOOGLE_API_KEY from the environment or .env, otherwise the local key file."""
    load_dotenv(BASE / ".env")
    key = os.environ.get("GOOGLE_API_KEY", "").strip()
    if not key and KEY_FILE.exists():
        key = KEY_FILE.read_text(encoding="utf-8").strip()
    if not key:
        raise SystemExit(f"No API key found. Set GOOGLE_API_KEY or put the key in {KEY_FILE.name}.")
    return key
