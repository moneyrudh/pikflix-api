import base64
import json
import os
import sys
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# API Keys and configuration
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
TMDB_API_KEY = os.getenv("TMDB_API_KEY")
TMDB_READ_ACCESS_TOKEN = os.getenv("TMDB_READ_ACCESS_TOKEN")
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
# Optional. Open Library gives identified clients (app name + contact in the User-Agent) 3 req/s instead of 1.
OPENLIBRARY_CONTACT = os.getenv("OPENLIBRARY_CONTACT")
# Optional but needed in production: without it, Semantic Scholar's anonymous tier is shared by everyone and throttled
SEMANTIC_SCHOLAR_API_KEY = os.getenv("SEMANTIC_SCHOLAR_API_KEY")
# Shared with the frontend's server (never its browser code): every /api request must carry it, so the
# backend is only reachable through the frontend's proxy routes, which also forward the visitor's IP.
BACKEND_SHARED_SECRET = os.getenv("BACKEND_SHARED_SECRET")

# Validate required env vars
_required = {
    "ANTHROPIC_API_KEY": ANTHROPIC_API_KEY,
    "TMDB_READ_ACCESS_TOKEN": TMDB_READ_ACCESS_TOKEN,
    "SUPABASE_URL": SUPABASE_URL,
    "SUPABASE_KEY": SUPABASE_KEY,
    "BACKEND_SHARED_SECRET": BACKEND_SHARED_SECRET,
}
_missing = [name for name, val in _required.items() if not val]
if _missing:
    print(f"Missing required environment variables: {', '.join(_missing)}", file=sys.stderr)
    sys.exit(1)


def _supabase_key_role(key: str) -> str:
    """'service_role', 'anon', a new-style key's kind ('secret' / 'publishable'), or 'unknown'."""
    if key.startswith("sb_"):
        return key.split("_")[1]
    try:
        payload = key.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))).get("role", "unknown")
    except (IndexError, ValueError):
        return "unknown"


# Every pikflix table has RLS with no policies, so only the service-role (secret) key can use them.
# The anon key is meant for browsers; on the backend it would make every query come back empty or fail.
if _supabase_key_role(SUPABASE_KEY or "") in ("anon", "publishable"):
    print("SUPABASE_KEY is the public anon key; the backend needs the service_role (secret) key", file=sys.stderr)
    sys.exit(1)

# Cache settings (in hours)
CACHE_DURATION = 24 * 7  # 1 week default cache
PROVIDER_CACHE_DURATION = 24  # streaming availability changes often
BOOK_CACHE_DURATION = 24 * 30  # book metadata is effectively static

# Agent chats: anonymous users' chats expire after this many days without activity; signed-up users' never do
ANONYMOUS_CHAT_RETENTION_DAYS = 30
CHAT_TITLE_MAX_CHARS = 80
# Usage limits on requests that cost Claude tokens. Chat: per user; guests get a lower daily cap since
# they're free to create. Search: per visitor IP (searches need no account).
CHAT_TURNS_PER_MINUTE = 15
CHAT_TURNS_PER_DAY_GUEST = 50
CHAT_TURNS_PER_DAY_USER = 200
SEARCHES_PER_MINUTE = 10
SEARCHES_PER_DAY = 150
LIBRARY_WRITES_PER_MINUTE = 120
LIBRARY_WRITES_PER_DAY = 3000

# Library: the seen titles a search tells Claude to avoid (most recently marked first, per shelf), and
# the largest page the library endpoints and agent tools return
SEEN_AVOID_LIST_MAX = 150
LIBRARY_PAGE_MAX = 50

# Books: ask Claude for extra picks so ones that fail verification don't leave the user short
# Watch searches show this many; when the user's seen items are being skipped, Claude is asked for more
# and the stream stops at the shown count (the same pattern as books)
WATCH_RESULTS_SHOWN = 9
WATCH_PICKS_WHEN_SKIPPING_SEEN = 12
BOOK_PICKS_REQUESTED = 12
BOOK_RESULTS_SHOWN = 9

# Papers: Claude plans keyword queries, Semantic Scholar returns real candidates, Claude ranks them
PAPER_QUERIES_MAX = 3
PAPER_RESULTS_PER_QUERY = 20
PAPER_CANDIDATES_MAX = 40
PAPER_RESULTS_SHOWN = 9

# Anthropic API settings
ANTHROPIC_MODEL = "claude-haiku-5-5"

# CORS
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")
]

# API Base URLs
TMDB_BASE_URL = "https://api.themoviedb.org/3"
OPENLIBRARY_BASE_URL = "https://openlibrary.org"
OPENLIBRARY_USER_AGENT = "PikFlix/1.0 (https://pikflix.app" + (f"; {OPENLIBRARY_CONTACT})" if OPENLIBRARY_CONTACT else ")")
# Open Library's published limits; shared by every request this process makes
OPENLIBRARY_REQUESTS_PER_SECOND = 3 if OPENLIBRARY_CONTACT else 1
SEMANTIC_SCHOLAR_BASE_URL = "https://api.semanticscholar.org/graph/v1"
# The introductory API-key limit; also polite on the shared anonymous tier
SEMANTIC_SCHOLAR_REQUESTS_PER_SECOND = 1
