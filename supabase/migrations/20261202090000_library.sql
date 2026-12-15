-- The user's library: one row per (user, item) holding both lists and the rating.
-- `ref` is the same "<type>:<id>" the agent uses (movie:603, book:OL893414W, paper:<id>).
-- Title and year are copied in by the backend when an item is marked (from the item itself, never from
-- the browser), so seen-avoid lists and searches over the library need no joins across the caches.
CREATE TABLE pikflix.library_items (
    owner_id   uuid NOT NULL REFERENCES auth.users (id) ON DELETE CASCADE,
    ref        text NOT NULL,
    media_type pikflix.media_type NOT NULL,
    title      text NOT NULL,
    year       integer,
    saved_at   timestamptz,
    seen_at    timestamptz,
    rating     smallint CHECK (rating IN (-1, 1, 2)),   -- not for me, liked, loved
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (owner_id, ref),
    CHECK (saved_at IS NOT NULL OR seen_at IS NOT NULL),  -- a row with neither is deleted instead
    CHECK (rating IS NULL OR seen_at IS NOT NULL)          -- only seen items are rated
);
CREATE INDEX library_items_seen_idx  ON pikflix.library_items (owner_id, seen_at DESC)  WHERE seen_at IS NOT NULL;
CREATE INDEX library_items_saved_idx ON pikflix.library_items (owner_id, saved_at DESC) WHERE saved_at IS NOT NULL;
ALTER TABLE pikflix.library_items ENABLE ROW LEVEL SECURITY;

-- A guest signed in to an existing account: fold the guest's library into it. Where both have the same
-- item, flags combine (earliest timestamp kept) and the account's rating wins. Returns rows merged.
-- Service role only.
CREATE FUNCTION pikflix.merge_library(p_from uuid, p_to uuid)
RETURNS integer
LANGUAGE sql
SECURITY DEFINER
SET search_path = ''
AS $$
  WITH merged AS (
    INSERT INTO pikflix.library_items AS acc (owner_id, ref, media_type, title, year, saved_at, seen_at, rating)
    SELECT p_to, g.ref, g.media_type, g.title, g.year, g.saved_at, g.seen_at, g.rating
      FROM pikflix.library_items g
     WHERE g.owner_id = p_from
    ON CONFLICT (owner_id, ref) DO UPDATE SET
      saved_at   = LEAST(acc.saved_at, EXCLUDED.saved_at),
      seen_at    = LEAST(acc.seen_at, EXCLUDED.seen_at),
      rating     = COALESCE(acc.rating, EXCLUDED.rating),
      updated_at = now()
    RETURNING 1
  )
  SELECT count(*)::integer FROM merged;
$$;
REVOKE ALL ON FUNCTION pikflix.merge_library(uuid, uuid) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION pikflix.merge_library(uuid, uuid) TO service_role;

-- Guest retention, now across everything a guest owns: anonymous users with no activity (chats, library)
-- within max_age. The backend deletes them through the Auth admin API (the supported way to remove a user:
-- it also clears their sessions and identities), which removes everything they own (cascades). Users who
-- signed up are no longer anonymous, so they never qualify. Supersedes delete_expired_anonymous_chats.
-- Service role only.
CREATE FUNCTION pikflix.inactive_guests(max_age interval DEFAULT interval '30 days', max_rows integer DEFAULT 500)
RETURNS SETOF uuid
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $$
  SELECT u.id FROM auth.users u
   WHERE u.is_anonymous
     AND u.created_at < now() - max_age
     AND NOT EXISTS (SELECT 1 FROM pikflix.chat_sessions s
                      WHERE s.owner_id = u.id AND s.last_active_at >= now() - max_age)
     AND NOT EXISTS (SELECT 1 FROM pikflix.library_items l
                      WHERE l.owner_id = u.id AND l.updated_at >= now() - max_age)
   ORDER BY u.created_at
   LIMIT max_rows;
$$;
REVOKE ALL ON FUNCTION pikflix.inactive_guests(interval, integer) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION pikflix.inactive_guests(interval, integer) TO service_role;

-- delete_expired_anonymous_chats stays until the backend that calls it is replaced; a later migration drops it.
