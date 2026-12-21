from typing import List, Literal, Optional, Dict, Any, Union
from enum import Enum, IntEnum
from pydantic import BaseModel, Field, model_validator
from datetime import date, datetime


# The watch subset of `MediaType`. The docstring is part of the schema sent to Claude
# (see the snapshot test), so notes go here instead.
class ContentType(str, Enum):
    """What a piece of content IS — movie or show."""
    MOVIE = "movie"
    SHOW = "show"


class ContentTypeMode(str, Enum):
    """What the user is requesting — movie, show, or both."""
    MOVIE = "movie"
    SHOW = "show"
    BOTH = "both"


class MediaType(str, Enum):
    """Every kind of item PikFlix can recommend. Mirrors the `pikflix.media_type` DB enum."""
    MOVIE = "movie"
    SHOW = "show"
    BOOK = "book"
    PAPER = "paper"


class RefType(str, Enum):
    """What a ref points at: any media type, or a person (writers, directors, actors)."""
    MOVIE = "movie"
    SHOW = "show"
    BOOK = "book"
    PAPER = "paper"
    PERSON = "person"


class MediaRef(BaseModel):
    """Stable identity of an item as `"<type>:<id>"` ("movie:603", "book:OL893414W", "person:5632").
    The id is the source system's (TMDB, Open Library work key, Semantic Scholar paperId), as a string.
    The agent only ever handles refs; the backend turns them into data."""
    type: RefType
    id: str

    @classmethod
    def parse(cls, value: str) -> "MediaRef":
        """Raises ValueError for anything that isn't `<known type>:<non-empty id>`."""
        kind, sep, ident = value.strip().partition(":")
        if not sep or not ident:
            raise ValueError(f"not a ref: {value!r}")
        return cls(type=RefType(kind), id=ident)

    def __str__(self) -> str:
        return f"{self.type.value}:{self.id}"


class Shelf(str, Enum):
    WATCH = "watch"
    READ = "read"


SHELF_MEDIA: Dict[Shelf, frozenset[MediaType]] = {
    Shelf.WATCH: frozenset({MediaType.MOVIE, MediaType.SHOW}),
    Shelf.READ: frozenset({MediaType.BOOK, MediaType.PAPER}),
}

# Media types the search pipeline can serve
SUPPORTED_MEDIA: frozenset[MediaType] = SHELF_MEDIA[Shelf.WATCH] | SHELF_MEDIA[Shelf.READ]


class Genre(BaseModel):
    id: int
    name: str


class ProductionCompany(BaseModel):
    id: int
    logo_path: Optional[str] = None
    name: str
    origin_country: str


class ProductionCountry(BaseModel):
    iso_3166_1: str
    name: str


class SpokenLanguage(BaseModel):
    english_name: str
    iso_639_1: str
    name: str


class Collection(BaseModel):
    id: int
    name: str
    poster_path: Optional[str] = None
    backdrop_path: Optional[str] = None


class TMDBVideo(BaseModel):
    """One entry of TMDB's /videos results (via append_to_response=videos)."""
    key: str
    site: str
    type: str
    name: Optional[str] = None
    official: bool = False
    iso_639_1: Optional[str] = None
    size: Optional[int] = None
    published_at: Optional[datetime] = None


class Trailer(BaseModel):
    """The single video chosen to show for a movie/show. `key` is the YouTube video id."""
    key: str
    name: Optional[str] = None
    official: bool = False
    language: Optional[str] = None


class Movie(BaseModel):
    id: int
    imdb_id: Optional[str] = None
    title: str
    original_title: Optional[str] = None
    original_language: Optional[str] = None
    overview: Optional[str] = None
    tagline: Optional[str] = None
    status: Optional[str] = None
    release_date: Optional[date] = None
    adult: Optional[bool] = False
    softcore: Optional[bool] = False
    budget: Optional[int] = 0
    revenue: Optional[int] = 0
    runtime: Optional[int] = None
    vote_average: Optional[float] = 0.0
    vote_count: Optional[int] = 0
    popularity: Optional[float] = 0.0
    video: Optional[bool] = False
    poster_path: Optional[str] = None
    backdrop_path: Optional[str] = None
    homepage: Optional[str] = None
    belongs_to_collection: Optional[Collection] = None
    genres: Optional[List[Genre]] = []
    production_companies: Optional[List[ProductionCompany]] = []
    production_countries: Optional[List[ProductionCountry]] = []
    spoken_languages: Optional[List[SpokenLanguage]] = []
    trailer: Optional[Trailer] = None
    videos_checked_at: Optional[datetime] = None
    last_updated: Optional[datetime] = None

    class Config:
        from_attributes = True


class Network(BaseModel):
    id: int
    logo_path: Optional[str] = None
    name: str
    origin_country: str


class Creator(BaseModel):
    id: int
    credit_id: Optional[str] = None
    name: str
    profile_path: Optional[str] = None


class Season(BaseModel):
    air_date: Optional[str] = None
    episode_count: Optional[int] = None
    id: int
    name: Optional[str] = None
    overview: Optional[str] = None
    poster_path: Optional[str] = None
    season_number: Optional[int] = None
    vote_average: Optional[float] = None


class EpisodeInfo(BaseModel):
    id: int
    name: Optional[str] = None
    overview: Optional[str] = None
    vote_average: Optional[float] = None
    vote_count: Optional[int] = None
    air_date: Optional[str] = None
    episode_number: Optional[int] = None
    episode_type: Optional[str] = None
    production_code: Optional[str] = None
    runtime: Optional[int] = None
    season_number: Optional[int] = None
    show_id: Optional[int] = None
    still_path: Optional[str] = None


class Show(BaseModel):
    id: int
    name: str
    original_name: Optional[str] = None
    original_language: Optional[str] = None
    overview: Optional[str] = None
    tagline: Optional[str] = None
    status: Optional[str] = None
    first_air_date: Optional[date] = None
    last_air_date: Optional[date] = None
    number_of_seasons: Optional[int] = None
    number_of_episodes: Optional[int] = None
    episode_run_time: Optional[List[int]] = []
    adult: Optional[bool] = False
    softcore: Optional[bool] = False
    vote_average: Optional[float] = 0.0
    vote_count: Optional[int] = 0
    popularity: Optional[float] = 0.0
    poster_path: Optional[str] = None
    backdrop_path: Optional[str] = None
    homepage: Optional[str] = None
    genres: Optional[List[Genre]] = []
    production_companies: Optional[List[ProductionCompany]] = []
    production_countries: Optional[List[ProductionCountry]] = []
    spoken_languages: Optional[List[SpokenLanguage]] = []
    networks: Optional[List[Network]] = []
    created_by: Optional[List[Creator]] = []
    origin_country: Optional[List[str]] = []
    languages: Optional[List[str]] = []
    seasons: Optional[List[Season]] = []
    last_episode_to_air: Optional[EpisodeInfo] = None
    next_episode_to_air: Optional[EpisodeInfo] = None
    in_production: Optional[bool] = None
    type: Optional[str] = None
    trailer: Optional[Trailer] = None
    videos_checked_at: Optional[datetime] = None
    last_updated: Optional[datetime] = None

    class Config:
        from_attributes = True


class Author(BaseModel):
    name: str
    id: Optional[str] = None  # Open Library author key, e.g. "OL79034A"


class Book(BaseModel):
    """A book at the work level (all editions together), identified by its Open Library work key."""
    id: str  # e.g. "OL893414W"
    title: str
    subtitle: Optional[str] = None
    authors: List[Author] = []
    first_publish_year: Optional[int] = None
    description: Optional[str] = None  # loaded on demand by GET /api/books/{id}
    description_checked_at: Optional[datetime] = None  # set once Open Library was asked, even if it had none
    cover_id: Optional[int] = None  # https://covers.openlibrary.org/b/id/{cover_id}-L.jpg
    isbns: List[str] = []  # ISBN-13 first; for Google Books lookups later
    subjects: List[str] = []
    page_count: Optional[int] = None  # median across editions
    edition_count: Optional[int] = None
    ia_ids: List[str] = []  # Internet Archive identifiers (borrow/read)
    ebook_access: Optional[str] = None  # "public" | "borrowable" | "printdisabled" | "no_ebook"
    last_updated: Optional[datetime] = None


class OpenLibraryEdition(BaseModel):
    title: Optional[str] = None
    cover_i: Optional[int] = None


class OpenLibraryEditions(BaseModel):
    docs: List[OpenLibraryEdition] = []


class OpenLibraryDoc(BaseModel):
    """One work from Open Library's search.json (only the requested `fields`)."""
    key: str  # "/works/OL893414W"
    title: str
    subtitle: Optional[str] = None
    author_name: List[str] = []
    author_key: List[str] = []
    first_publish_year: Optional[int] = None
    cover_i: Optional[int] = None
    isbn: List[str] = []
    ia: List[str] = []
    ebook_access: Optional[str] = None
    edition_count: Optional[int] = None
    number_of_pages_median: Optional[int] = None
    subject: List[str] = []
    # The edition that best matched the search. Translated works are catalogued under their original
    # title ("L'étranger"), so this is where "The Stranger" shows up.
    editions: Optional[OpenLibraryEditions] = None

    @property
    def work_id(self) -> str:
        return self.key.rsplit("/", 1)[-1]

    @property
    def titles(self) -> List[str]:
        """The work's title plus the matched edition's, for comparing against a pick."""
        edition_titles = [e.title for e in (self.editions.docs if self.editions else []) if e.title]
        return [self.title, *edition_titles]

    def to_book(self, title: Optional[str] = None) -> Book:
        """`title` overrides the work's title, e.g. the English edition title of a translated work."""
        # Popular works list hundreds of ISBNs and subjects; keep a useful handful
        isbns = sorted(self.isbn, key=lambda i: len(i) != 13)[:10]
        # Some works have no cover of their own while the matched edition does
        edition_cover = next((e.cover_i for e in (self.editions.docs if self.editions else []) if e.cover_i), None)
        return Book(
            id=self.work_id,
            title=title or self.title,
            subtitle=self.subtitle,
            authors=[Author(name=name, id=key) for name, key in zip(self.author_name, self.author_key)]
                    or [Author(name=name) for name in self.author_name],
            first_publish_year=self.first_publish_year,
            cover_id=self.cover_i or edition_cover,
            isbns=isbns,
            subjects=self.subject[:10],
            page_count=self.number_of_pages_median,
            edition_count=self.edition_count,
            ia_ids=self.ia[:5],
            ebook_access=self.ebook_access,
        )


class Paper(BaseModel):
    """A research paper, identified by its Semantic Scholar paperId."""
    id: str
    title: str
    authors: List[Author] = []
    year: Optional[int] = None
    publication_date: Optional[date] = None
    venue: Optional[str] = None
    abstract: Optional[str] = None
    tldr: Optional[str] = None  # Semantic Scholar's machine-generated one-line summary
    doi: Optional[str] = None
    arxiv_id: Optional[str] = None
    citation_count: Optional[int] = None
    fields_of_study: List[str] = []
    open_access_pdf: Optional[str] = None


class S2Author(BaseModel):
    authorId: Optional[str] = None
    name: str


class S2Paper(BaseModel):
    """One result from Semantic Scholar's /paper/search (only the requested `fields`)."""
    paperId: str
    title: str
    abstract: Optional[str] = None
    year: Optional[int] = None
    venue: Optional[str] = None
    authors: List[S2Author] = []
    citationCount: Optional[int] = None
    publicationDate: Optional[date] = None
    fieldsOfStudy: Optional[List[str]] = None
    externalIds: Optional[Dict[str, Any]] = None
    openAccessPdf: Optional[Dict[str, Any]] = None
    tldr: Optional[Dict[str, Any]] = None

    @property
    def doi(self) -> Optional[str]:
        return (self.externalIds or {}).get("DOI")

    @property
    def arxiv_id(self) -> Optional[str]:
        return (self.externalIds or {}).get("ArXiv")

    def to_paper(self) -> Paper:
        return Paper(
            id=self.paperId,
            title=self.title,
            authors=[Author(name=a.name, id=a.authorId) for a in self.authors],
            year=self.year,
            publication_date=self.publicationDate,
            venue=self.venue or None,
            abstract=self.abstract,
            tldr=(self.tldr or {}).get("text"),
            doi=self.doi,
            arxiv_id=self.arxiv_id,
            citation_count=self.citationCount,
            fields_of_study=self.fieldsOfStudy or [],
            open_access_pdf=(self.openAccessPdf or {}).get("url") or None,
        )


class RecommendationSummary(BaseModel):
    title: str
    year: Optional[int] = None
    reason: Optional[str] = None


class ConversationTurn(BaseModel):
    query: str
    recommendations: List[RecommendationSummary] = []


class UserQuery(BaseModel):
    query: str = Field(..., description="Natural language description of what to watch")
    media_types: List[MediaType] = Field(default_factory=list, description="Non-empty subset of one shelf")
    content_type: Optional[ContentTypeMode] = Field(None, description="Legacy: mapped to media_types when those are absent")
    history: Optional[List[ConversationTurn]] = None
    web_search: bool = False
    include_seen: bool = False  # signed-in or guest users: also show items they've marked seen

    @model_validator(mode="after")
    def _resolve_media_types(self) -> "UserQuery":
        if "media_types" in self.model_fields_set:
            if not self.media_types:
                raise ValueError("media_types must not be empty")
        else:
            mode = self.content_type or ContentTypeMode.MOVIE
            self.media_types = (
                [MediaType.MOVIE, MediaType.SHOW] if mode == ContentTypeMode.BOTH else [MediaType(mode.value)]
            )
        self.media_types = list(dict.fromkeys(self.media_types))  # dedupe, keep order

        requested = frozenset(self.media_types)
        if not any(requested <= shelf for shelf in SHELF_MEDIA.values()):
            raise ValueError("media_types must all come from the same shelf (watch or read)")
        unsupported = requested - SUPPORTED_MEDIA
        if unsupported:
            raise ValueError(f"not supported yet: {', '.join(sorted(m.value for m in unsupported))}")
        if requested == SHELF_MEDIA[Shelf.READ]:
            # Books and papers use different pipelines; mixing them waits for the Watch/Read tabs
            raise ValueError("books and papers can't be searched together yet")
        return self

    @property
    def shelf(self) -> Shelf:
        return next(shelf for shelf, media in SHELF_MEDIA.items() if frozenset(self.media_types) <= media)

    @property
    def watch_mode(self) -> ContentTypeMode:
        """The watch request as the prompt layer's mode (movie, show, or both)."""
        if len(self.media_types) > 1:
            return ContentTypeMode.BOTH
        return ContentTypeMode(self.media_types[0].value)


class ProviderRequest(BaseModel):
    content_id: int
    content_type: ContentType = ContentType.MOVIE
    region: str


class ProviderResponse(BaseModel):
    id: int
    results: Dict[str, Any]


# --- Recommendation stream (NDJSON). One model per event type; each line is `event.model_dump_json()`.

class InitEvent(BaseModel):
    type: Literal["init"] = "init"
    query: str
    media_types: List[MediaType]
    content_type: Optional[ContentTypeMode] = None  # legacy watch mode; None for read requests


class ContentEvent(BaseModel):
    """Legacy per-result event. Sent alongside `ItemEvent` until the client reads `item`."""
    type: Literal["content"] = "content"
    content_type: ContentType
    reason: Optional[str] = None
    data: Union[Movie, Show]


class Rating(IntEnum):
    NOT_FOR_ME = -1
    LIKED = 1
    LOVED = 2


class LibraryState(BaseModel):
    """An item's place in the user's library."""
    saved: bool = False
    seen: bool = False
    rating: Optional[Rating] = None


class LibraryRow(BaseModel):
    """A pikflix.library_items row (only what's read back)."""
    ref: str
    media_type: MediaType
    title: str
    year: Optional[int] = None
    saved_at: Optional[datetime] = None
    seen_at: Optional[datetime] = None
    rating: Optional[Rating] = None

    @property
    def state(self) -> LibraryState:
        return LibraryState(saved=self.saved_at is not None, seen=self.seen_at is not None, rating=self.rating)


class ItemEvent(BaseModel):
    """One result: the item plus why Claude picked it (`reason` describes the pick, not the item)."""
    type: Literal["item"] = "item"
    media_type: MediaType
    reason: Optional[str] = None
    data: Union[Movie, Show, Book, Paper]
    library: Optional[LibraryState] = None  # when the request came from a user (guest or signed in)


class DoneEvent(BaseModel):
    """Last event of a successful stream."""
    type: Literal["done"] = "done"
    count: int     # results sent
    dropped: int   # picks that couldn't be resolved or failed


class ErrorEvent(BaseModel):
    """Last event of a failed stream. Results sent before it are still valid."""
    type: Literal["error"] = "error"
    message: str


# --- Agent chats

class ChatSession(BaseModel):
    """A conversation with the agent, owned by one (possibly anonymous) user."""
    id: str
    owner_id: str
    title: str
    seen_refs: List[str] = []
    created_at: datetime
    last_active_at: datetime


class ChatSessionSummary(BaseModel):
    """What the sidebar lists."""
    id: str
    title: str
    last_active_at: datetime


class ChatMessage(BaseModel):
    """One Messages API message, stored verbatim (content blocks as JSON) so a turn replays exactly."""
    seq: int
    role: Literal["user", "assistant"]
    content: List[Dict[str, Any]]
