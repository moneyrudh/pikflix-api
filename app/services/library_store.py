import logging
from datetime import datetime, timezone
from functools import cache
from typing import Dict, List, Literal, Optional, Sequence, Tuple

from app.config import SEEN_AVOID_LIST_MAX
from app.models import LibraryRow, LibraryState, MediaType, Rating
from app.services.supabase_service import SupabaseService, get_supabase_service

logger = logging.getLogger(__name__)

LibraryList = Literal["saved", "seen"]
RatingFilter = Literal["loved", "liked", "not_for_me", "unrated"]
_RATING_VALUES = {"loved": Rating.LOVED, "liked": Rating.LIKED, "not_for_me": Rating.NOT_FOR_ME}
_COLUMNS = "ref,media_type,title,year,saved_at,seen_at,rating"
SHELF_ROWS_MAX = 5000  # a search loads the user's library for its shelf; far more than anyone marks


class LibraryStore:
    """The user's saved and seen items (pikflix.library_items). Every query is scoped to its owner."""

    def __init__(self, supabase: SupabaseService) -> None:
        self._supabase = supabase

    async def get(self, owner_id: str, ref: str) -> Optional[LibraryRow]:
        db = await self._supabase.db()
        result = await (db.table("library_items").select(_COLUMNS)
                        .eq("owner_id", owner_id).eq("ref", ref).limit(1).execute())
        return LibraryRow.model_validate(result.data[0]) if result.data else None

    async def put(self, owner_id: str, ref: str, media_type: MediaType, title: str, year: Optional[int],
                  state: LibraryState, previous: Optional[LibraryRow]) -> None:
        """Write the item's new state, keeping the original saved/seen times; neither → the row goes."""
        db = await self._supabase.db()
        if not state.saved and not state.seen:
            await db.table("library_items").delete().eq("owner_id", owner_id).eq("ref", ref).execute()
            return
        now = datetime.now(timezone.utc).isoformat()

        def stamp(on: bool, before: Optional[datetime]) -> Optional[str]:
            return (before.isoformat() if before else now) if on else None

        await db.table("library_items").upsert({
            "owner_id": owner_id, "ref": ref, "media_type": media_type.value, "title": title, "year": year,
            "saved_at": stamp(state.saved, previous.saved_at if previous else None),
            "seen_at": stamp(state.seen, previous.seen_at if previous else None),
            "rating": int(state.rating) if state.rating is not None else None,
            "updated_at": now,
        }, on_conflict="owner_id,ref").execute()

    async def page(self, owner_id: str, which: LibraryList, media_types: Sequence[MediaType] = (),
                   rating: Optional[RatingFilter] = None, query: Optional[str] = None,
                   offset: int = 0, limit: int = 20) -> Tuple[List[LibraryRow], int]:
        """One list, most recently marked first, with its total for the same filters."""
        db = await self._supabase.db()
        column = "saved_at" if which == "saved" else "seen_at"
        request = (db.table("library_items").select(_COLUMNS, count="exact")
                   .eq("owner_id", owner_id).not_.is_(column, "null"))
        if media_types:
            request = request.in_("media_type", [m.value for m in media_types])
        if rating == "unrated":
            request = request.is_("rating", "null")
        elif rating is not None:
            request = request.eq("rating", int(_RATING_VALUES[rating]))
        if query:
            request = request.ilike("title", f"%{query}%")
        result = await request.order(column, desc=True).range(offset, offset + limit - 1).execute()
        return [LibraryRow.model_validate(row) for row in result.data], result.count or 0

    async def counts(self, owner_id: str) -> Dict[str, int]:
        db = await self._supabase.db()
        saved = await (db.table("library_items").select("ref", count="exact", head=True)
                       .eq("owner_id", owner_id).not_.is_("saved_at", "null").execute())
        seen = await (db.table("library_items").select("ref", count="exact", head=True)
                      .eq("owner_id", owner_id).not_.is_("seen_at", "null").execute())
        return {"saved": saved.count or 0, "seen": seen.count or 0}

    async def shelf(self, owner_id: str, media_types: Sequence[MediaType]) -> List[LibraryRow]:
        """Everything the user marked within these media types, most recently seen first (then saved)."""
        db = await self._supabase.db()
        result = await (db.table("library_items").select(_COLUMNS)
                        .eq("owner_id", owner_id).in_("media_type", [m.value for m in media_types])
                        .order("seen_at", desc=True, nullsfirst=False).limit(SHELF_ROWS_MAX).execute())
        return [LibraryRow.model_validate(row) for row in result.data]

    async def merge(self, from_owner: str, to_owner: str) -> int:
        """Fold a guest's library into an account (see the merge_library SQL function)."""
        db = await self._supabase.db()
        result = await db.rpc("merge_library", {"p_from": from_owner, "p_to": to_owner}).execute()
        return int(result.data or 0)

    async def inactive_guests(self, days: int, max_rows: int = 500) -> List[str]:
        """Guest users with no chat or library activity in `days` (see the inactive_guests SQL function)."""
        db = await self._supabase.db()
        result = await db.rpc("inactive_guests", {"max_age": f"{days} days", "max_rows": max_rows}).execute()
        return [row if isinstance(row, str) else row["inactive_guests"] for row in result.data or []]


def avoid_list(rows: Sequence[LibraryRow], limit: int = SEEN_AVOID_LIST_MAX) -> List[str]:
    """The seen titles a search tells Claude to skip, most recently seen first."""
    return [f"{row.title} ({row.year})" if row.year else row.title for row in rows if row.seen_at][:limit]


@cache
def get_library_store() -> LibraryStore:
    return LibraryStore(get_supabase_service())
