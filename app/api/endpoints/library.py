import asyncio
import logging
from typing import Any, Dict, List, Optional, Tuple, Union

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from app.auth import CurrentUser, get_current_user
from app.config import LIBRARY_PAGE_MAX, LIBRARY_WRITES_PER_DAY, LIBRARY_WRITES_PER_MINUTE
from app.models import Book, LibraryState, MediaRef, MediaType, Movie, Paper, Rating, RefType, Show
from app.services.hydrate import Hydrator, get_hydrator
from app.services.library_store import LibraryList, LibraryStore, RatingFilter, get_library_store
from app.services.rate_limit import UsageLimits, get_usage_limits

logger = logging.getLogger(__name__)
router = APIRouter()

Item = Union[Movie, Show, Book, Paper]


class LibraryUpdate(BaseModel):
    """Only the fields sent change. Rating implies seen; un-seeing clears the rating."""
    saved: Optional[bool] = None
    seen: Optional[bool] = None
    rating: Optional[Rating] = None  # send null to clear


class LibraryEntry(BaseModel):
    ref: str
    media_type: MediaType
    data: Item
    library: LibraryState


class LibraryPage(BaseModel):
    total: int
    items: List[LibraryEntry]


def title_and_year(item: Item) -> Tuple[str, Optional[int]]:
    if isinstance(item, Show):
        return item.name, item.first_air_date.year if item.first_air_date else None
    if isinstance(item, Movie):
        return item.title, item.release_date.year if item.release_date else None
    if isinstance(item, Book):
        return item.title, item.first_publish_year
    return item.title, item.year


def _parse_ref(ref: str) -> MediaRef:
    try:
        parsed = MediaRef.parse(ref)
    except ValueError:
        raise HTTPException(status_code=400, detail="Not an item")
    if parsed.type == RefType.PERSON:
        raise HTTPException(status_code=400, detail="Only movies, shows, books and papers can be saved")
    return parsed


@router.put("/{ref}")
async def update_item(
    ref: str,
    body: LibraryUpdate,
    user: CurrentUser = Depends(get_current_user),
    store: LibraryStore = Depends(get_library_store),
    hydrator: Hydrator = Depends(get_hydrator),
    limits: UsageLimits = Depends(get_usage_limits),
) -> Dict[str, Any]:
    """Save/unsave, mark seen/unseen, or rate an item."""
    parsed = _parse_ref(ref)
    await limits.enforce("library", user.id, LIBRARY_WRITES_PER_MINUTE, LIBRARY_WRITES_PER_DAY, "today's limit for list changes")

    previous = await store.get(user.id, str(parsed))
    state = previous.state if previous else LibraryState()
    sent = body.model_fields_set
    if "saved" in sent and body.saved is not None:
        state.saved = body.saved
    if "seen" in sent and body.seen is not None:
        state.seen = body.seen
        if not body.seen:
            state.rating = None
    if "rating" in sent:
        state.rating = body.rating
        if body.rating is not None:
            state.seen = True

    if previous is not None:
        title, year = previous.title, previous.year
    else:
        item = await hydrator.hydrate(parsed)  # title and year come from the item, never from the client
        if item is None:
            raise HTTPException(status_code=404, detail="Item not found")
        title, year = title_and_year(item)
    await store.put(user.id, str(parsed), MediaType(parsed.type.value), title, year, state, previous)
    return {"ref": str(parsed), "library": state.model_dump(mode="json")}


@router.get("/summary")
async def summary(
    user: CurrentUser = Depends(get_current_user),
    store: LibraryStore = Depends(get_library_store),
) -> Dict[str, int]:
    """How many saved and seen items (the search page shows "Include seen" only once something is seen)."""
    return await store.counts(user.id)


@router.get("", response_model=LibraryPage)
async def list_items(
    which: LibraryList = Query(..., alias="list"),
    media_types: Optional[str] = Query(None, description="Comma-separated, e.g. movie,show"),
    rating: Optional[RatingFilter] = None,
    q: Optional[str] = Query(None, max_length=100),
    offset: int = Query(0, ge=0),
    limit: int = Query(24, ge=1, le=LIBRARY_PAGE_MAX),
    user: CurrentUser = Depends(get_current_user),
    store: LibraryStore = Depends(get_library_store),
    hydrator: Hydrator = Depends(get_hydrator),
) -> LibraryPage:
    """One page of the saved or seen list, most recently marked first, each with its full item."""
    try:
        types = [MediaType(m) for m in media_types.split(",") if m] if media_types else []
    except ValueError:
        raise HTTPException(status_code=422, detail="Unknown media type")
    rows, total = await store.page(user.id, which, types, rating, q, offset, limit)
    items = await asyncio.gather(*(hydrator.hydrate(MediaRef.parse(row.ref)) for row in rows))
    entries = [LibraryEntry(ref=row.ref, media_type=row.media_type, data=item, library=row.state)
               for row, item in zip(rows, items) if item is not None]
    if len(entries) < len(rows):
        logger.warning("Couldn't load %d library items for %s", len(rows) - len(entries), user.id)
    return LibraryPage(total=total, items=entries)
