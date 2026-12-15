# PikFlix API

PikFlix is a FastAPI backend that helps people find movies, TV shows, books and research papers using natural language.

Use **recommendations** for a single search or **chat** to refine results over several turns. Both stream newline-delimited JSON (NDJSON) so the frontend can display results as they arrive.

- **Movies and TV:** Claude suggests titles. TMDB supplies metadata and regional watch providers.
- **Books:** PikFlix checks Claude’s picks against Open Library and caches recommended books in Supabase.
- **Research papers:** Claude plans keyword searches and ranks results from Semantic Scholar. Only papers returned by the search can appear in the results.

## Local setup

Use Python 3.11 to match the Docker image. You’ll need Anthropic and TMDB credentials, a Supabase project with the schema in [`supabase/migrations/`](supabase/migrations/), and a secret shared with the frontend server.

### 1. Install dependencies

```sh
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure the backend

Create `.env` in the project root. Replace the placeholders with your server-side values. The application exits at startup if any of these five settings are missing.

```dotenv
ANTHROPIC_API_KEY=...
TMDB_READ_ACCESS_TOKEN=...
SUPABASE_URL=...
SUPABASE_KEY=...
BACKEND_SHARED_SECRET=...
```

Use a Supabase `service_role` or secret key. The backend rejects `anon` and publishable keys. Keep both `SUPABASE_KEY` and `BACKEND_SHARED_SECRET` out of browser code.

Optional settings in [`app/config.py`](app/config.py):

| Variable | Purpose |
| --- | --- |
| `CORS_ORIGINS` | Comma-separated origins. Defaults to `http://localhost:3000`. |
| `OPENLIBRARY_CONTACT` | Adds contact information to the Open Library user agent and raises the client limit from one to three requests per second. |
| `SEMANTIC_SCHOLAR_API_KEY` | Recommended in production to avoid throttling on the shared anonymous tier. |
| `TMDB_API_KEY` | Read by configuration but not required at startup. It does not replace `TMDB_READ_ACCESS_TOKEN`. |

<!-- TODO: Document the verified procedure for applying migrations to a fresh Supabase project. -->

### 3. Start the API

```sh
uvicorn app.main:app --reload
```

Check `GET /health` without the frontend proxy. A running server returns:

```json
{"status":"ok"}
```

### Docker alternative

With `.env` configured, build and run the container instead of starting Uvicorn locally:

```sh
docker build -t pikflix-api .
docker run -p 8000:8000 --env-file .env pikflix-api
```

The container listens on `PORT` when set, otherwise `8000`.

## Calling the API

Route `/api/` requests through the frontend’s server-side proxy. It supplies `X-Pikflix-Proxy-Secret` from `BACKEND_SHARED_SECRET` and forwards the visitor’s IP in `X-Pikflix-Client-Ip` for search rate limits. A missing or incorrect secret returns `403` for non-`OPTIONS` requests.

Search does not require an account. Chat and chat history also require a Supabase access token in the `Authorization` header using the Bearer scheme. Anonymous Supabase users can chat.

| Method and path | Purpose |
| --- | --- |
| `POST /api/recommendations/` | Stream recommendations for a query. |
| `POST /api/providers/` | Look up watch providers for a title and region. |
| `GET /api/books/{book_id}` | Fetch a previously recommended book by Open Library work key, such as `OL893414W`. |
| `POST /api/chat` | Start or continue a conversation. |
| `GET /api/chats` | List the user’s chats, most recently active first. |
| `GET /api/chats/{session_id}` | Reopen a saved conversation. |
| `DELETE /api/chats/{session_id}` | Delete a conversation. |

### Start a chat

Send a JSON body to `POST /api/chat` through the proxy. Omit `session_id` to start a new conversation:

```json
{"message":"Recommend a science fiction novel and a movie with a similar theme."}
```

Read the response one JSON object per line. The first event contains `session_id` and `title`. Include that `session_id` alongside the next `message` to continue the conversation. Messages must contain non-whitespace text and cannot exceed 2,000 characters.

A daily cleanup removes anonymous chats after 30 days of inactivity. This expiry does not apply to registered users.

## Development

- [`app/main.py`](app/main.py) registers routes, middleware and the cleanup task.
- [`app/api/endpoints/`](app/api/endpoints/) handles recommendations, providers, books, chat, history and accounts.
- [`app/agent/`](app/agent/) runs Claude’s tool calls, validates replies and streams chat events.
- [`app/services/`](app/services/) contains external API clients, caching, chat storage and usage limits.
- [`app/config.py`](app/config.py) defines the Claude model, cache lifetimes and rate limits.
- [`tests/`](tests/) contains the pytest suite. The shared fixture supplies a default `BACKEND_SHARED_SECRET` and mocks usage limits. Other required configuration is still checked at import time.

## License

MIT
