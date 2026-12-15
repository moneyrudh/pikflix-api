import asyncio
import json
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

import httpx
import pytest

from app.auth import CurrentUser, get_current_user, get_optional_user
from app.config import SEEN_AVOID_LIST_MAX, WATCH_PICKS_WHEN_SKIPPING_SEEN, WATCH_RESULTS_SHOWN
from app.main import app
from app.models import LibraryRow, LibraryState, MediaType, Movie, Rating
from app.prompts import get_recommendation_user_message
from app.schemas import ContentRecommendation
from app.models import ContentType, ContentTypeMode
from app.services.anthropic_service import get_anthropic_service
from app.services.hydrate import get_hydrator
from app.services.library_store import avoid_list, get_library_store
from app.services.openlibrary_service import get_openlibrary_service
from app.services.supabase_service import SupabaseService, get_supabase_service
from app.services.tmdb_service import get_tmdb_service
from tests.frontend import FRONTEND

MAYA = CurrentUser(id="aaaaaaaa-1111-1111-1111-111111111111", is_anonymous=False)
NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)
MOVIES = {n: Movie(id=n, title=t, release_date=date(y, 1, 2)) for n, t, y in
          [(1, "Arrival", 2016), (2, "Sicario", 2015), (3, "Enemy", 2014), (4, "Prisoners", 2013),
           (5, "Incendies", 2010), (6, "Dune", 2021), (7, "Polytechnique", 2009), (8, "Maelstrom", 2000),
           (9, "Blade Runner 2049", 2017), (10, "Dune: Part Two", 2024), (11, "Zodiac", 2007), (12, "Se7en", 1995)]}


class FakeLibrary:
    def __init__(self, rows: Optional[List[LibraryRow]] = None) -> None:
        self.rows: Dict[str, LibraryRow] = {r.ref: r for r in rows or []}
        self.puts: List[tuple] = []

    async def get(self, owner_id, ref):
        return self.rows.get(ref)

    async def put(self, owner_id, ref, media_type, title, year, state, previous):
        self.puts.append((ref, title, year, state))
        if not state.saved and not state.seen:
            self.rows.pop(ref, None)
        else:
            self.rows[ref] = LibraryRow(ref=ref, media_type=media_type, title=title, year=year,
                                        saved_at=NOW if state.saved else None, seen_at=NOW if state.seen else None,
                                        rating=state.rating)

    async def page(self, owner_id, which, media_types=(), rating=None, query=None, offset=0, limit=20):
        rows = [r for r in self.rows.values() if (r.saved_at if which == "saved" else r.seen_at)]
        return rows[offset:offset + limit], len(rows)

    async def counts(self, owner_id):
        return {"saved": sum(1 for r in self.rows.values() if r.saved_at),
                "seen": sum(1 for r in self.rows.values() if r.seen_at)}

    async def shelf(self, owner_id, media_types):
        return [r for r in self.rows.values() if r.media_type in media_types]


class FakeHydrator:
    async def hydrate(self, ref):
        return MOVIES.get(int(ref.id)) if ref.type.value == "movie" else None


def seen_row(n: int, rating: Optional[Rating] = None) -> LibraryRow:
    m = MOVIES[n]
    return LibraryRow(ref=f"movie:{n}", media_type=MediaType.MOVIE, title=m.title, year=m.release_date.year,
                      seen_at=NOW, rating=rating)


def call(method: str, path: str, library: FakeLibrary, body: Optional[dict] = None) -> httpx.Response:
    app.dependency_overrides = {get_current_user: lambda: MAYA, get_library_store: lambda: library,
                                get_hydrator: FakeHydrator}

    async def run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test", headers=FRONTEND) as client:
            return await client.request(method, path, json=body)

    try:
        return asyncio.run(run())
    finally:
        app.dependency_overrides = {}


# --- Library endpoints

def test_saving_a_new_item_takes_title_and_year_from_the_item():
    library = FakeLibrary()
    response = call("PUT", "/api/library/movie:1", library, {"saved": True, "title": "ignored"})
    assert response.status_code == 200
    assert response.json() == {"ref": "movie:1", "library": {"saved": True, "seen": False, "rating": None}}
    assert library.puts[0][:3] == ("movie:1", "Arrival", 2016)


def test_rating_implies_seen_and_unseeing_clears_the_rating():
    library = FakeLibrary()
    rated = call("PUT", "/api/library/movie:1", library, {"rating": 2}).json()["library"]
    assert rated == {"saved": False, "seen": True, "rating": 2}
    unseen = call("PUT", "/api/library/movie:1", library, {"seen": False}).json()["library"]
    assert unseen == {"saved": False, "seen": False, "rating": None}
    assert "movie:1" not in library.rows  # neither saved nor seen: the row goes


def test_clearing_just_the_rating_keeps_seen():
    library = FakeLibrary([seen_row(1, Rating.LIKED)])
    assert call("PUT", "/api/library/movie:1", library, {"rating": None}).json()["library"] == \
        {"saved": False, "seen": True, "rating": None}


@pytest.mark.parametrize("ref, status", [("person:7", 400), ("nonsense", 400), ("movie:999", 404)])
def test_bad_refs(ref, status):
    assert call("PUT", f"/api/library/{ref}", FakeLibrary(), {"saved": True}).status_code == status


def test_listing_hydrates_items_and_counts():
    library = FakeLibrary([seen_row(1, Rating.LOVED), seen_row(2)])
    page = call("GET", "/api/library?list=seen&limit=10", library).json()
    assert page["total"] == 2
    assert [(i["ref"], i["data"]["title"], i["library"]["rating"]) for i in page["items"]] == \
        [("movie:1", "Arrival", 2), ("movie:2", "Sicario", None)]
    assert call("GET", "/api/library/summary", library).json() == {"saved": 0, "seen": 2}


def test_list_paging_is_capped():
    assert call("GET", "/api/library?list=seen&limit=500", FakeLibrary()).status_code == 422


# --- Avoid list and prompt

def test_avoid_list_is_seen_titles_capped():
    rows = [seen_row(n) for n in MOVIES] + [LibraryRow(ref="movie:99", media_type=MediaType.MOVIE, title="Only saved", saved_at=NOW)]
    titles = avoid_list(rows, limit=3)
    assert titles == ["Arrival (2016)", "Sicario (2015)", "Enemy (2014)"]
    assert len(avoid_list([seen_row(1)] * (SEEN_AVOID_LIST_MAX + 5))) == SEEN_AVOID_LIST_MAX


def test_prompt_lists_titles_to_avoid():
    message = get_recommendation_user_message("slow thrillers", ContentTypeMode.MOVIE, avoid=["Arrival (2016)"])
    assert "already seen these, so don't recommend any of them:\n- Arrival (2016)" in message
    assert "already" not in get_recommendation_user_message("slow thrillers", ContentTypeMode.MOVIE)


# --- Seen-aware search

class FakeAnthropic:
    def __init__(self) -> None:
        self.kwargs: Dict[str, Any] = {}

    async def get_recommendations(self, query, history, mode, web_search, stats=None, **kwargs):
        self.kwargs = kwargs
        for movie in MOVIES.values():  # Claude ignores the avoid list entirely: the id filter must catch it
            yield ContentRecommendation(title=movie.title, year=movie.release_date.year, reason="r",
                                        content_type=ContentType.MOVIE)


class FakeCache:
    is_fresh_content = staticmethod(lambda row: True)

    async def get_content_by_title(self, title, year, content_type):
        movie = next(m for m in MOVIES.values() if m.title == title)
        return {"id": movie.id, "title": movie.title, "release_date": movie.release_date.isoformat(),
                "last_updated": NOW.isoformat()}


def search(library: Optional[FakeLibrary], include_seen: bool = False):
    anthropic = FakeAnthropic()
    overrides = {get_anthropic_service: lambda: anthropic, get_supabase_service: FakeCache, get_tmdb_service: object,
                 get_openlibrary_service: object, get_optional_user: lambda: MAYA if library else None}
    if library:
        overrides[get_library_store] = lambda: library
    app.dependency_overrides = overrides

    async def run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test", headers=FRONTEND) as client:
            r = await client.post("/api/recommendations/", json={"query": "q", "include_seen": include_seen})
            return [json.loads(line) for line in r.text.splitlines()]

    try:
        return asyncio.run(run()), anthropic
    finally:
        app.dependency_overrides = {}


def test_seen_items_are_skipped_and_the_stream_stops_at_the_usual_count():
    events, anthropic = search(FakeLibrary([seen_row(1, Rating.LOVED), seen_row(2)]))
    items = [e for e in events if e["type"] == "item"]
    assert anthropic.kwargs["count"] == WATCH_PICKS_WHEN_SKIPPING_SEEN
    assert anthropic.kwargs["avoid"] == ["Arrival (2016)", "Sicario (2015)"]
    assert len(items) == WATCH_RESULTS_SHOWN
    assert not {"Arrival", "Sicario"} & {i["data"]["title"] for i in items}
    assert all(i["library"] == {"saved": False, "seen": False, "rating": None} for i in items)
    assert events[-1]["type"] == "done"


def test_include_seen_shows_them_labelled():
    events, anthropic = search(FakeLibrary([seen_row(1, Rating.LOVED)]), include_seen=True)
    items = {e["data"]["title"]: e["library"] for e in events if e["type"] == "item"}
    assert anthropic.kwargs["avoid"] is None and anthropic.kwargs["count"] == WATCH_RESULTS_SHOWN
    assert items["Arrival"] == {"saved": False, "seen": True, "rating": 2}
    assert len(items) == len(MOVIES)  # nothing skipped, no cap


def test_anonymous_search_is_unchanged():
    events, anthropic = search(None)
    items = [e for e in events if e["type"] == "item"]
    assert anthropic.kwargs["avoid"] is None and len(items) == len(MOVIES)
    assert all(i["library"] is None for i in items)
