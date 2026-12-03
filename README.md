# Semantic Audio Search

> **Status: Active development (MVP in progress)**

Search inside long-form media using natural language. Submit a YouTube URL, process it asynchronously, then query the indexed content to get relevant transcript moments and timestamps.

---

## Current Architecture

```
Client -> FastAPI backend -> RabbitMQ -> transcription_worker -> embedding_queue -> embedding_worker
                      |
                      +-> PostgreSQL (content metadata, users, history)
```

### What is implemented now

- Backend API with content, search, auth, and history routes
- `POST /content/process` reuses content that is already processed and queues new or failed content on RabbitMQ
- `transcription_worker`: `yt-dlp + ffmpeg + Whisper`, publishes transcript segments to `embedding_queue`
- `embedding_worker`: chunks the transcript, embeds it with OpenAI and stores it in pgvector
- Workers report progress via the backend's internal status endpoint; any error marks the content `failed`
- Semantic search: pgvector cosine similarity over the content's chunks, returns timestamps and transcript text; drops low scores and merges overlapping chunks
- Live processing status over Server-Sent Events (`/content/{id}/events`)
- Automated tests for all three services, plus a search-quality suite with real embeddings

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend API | FastAPI, SQLAlchemy, Pydantic |
| Message Broker | RabbitMQ |
| Transcription | OpenAI Whisper, yt-dlp, ffmpeg |
| Database | PostgreSQL |
| Infra | Docker, Docker Compose |

---

## API Endpoints (Current)

### Content
| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/v1/content/preview` | Fetch metadata preview before processing |
| `POST` | `/api/v1/content/process` | Submit content for async processing |
| `GET` | `/api/v1/content/{id}` | Get content metadata |
| `GET` | `/api/v1/content/{id}/status` | Get processing status (one-off) |
| `GET` | `/api/v1/content/{id}/events` | Live status stream (Server-Sent Events) |

Possible statuses in code: `pending`, `extracting_media`, `transcribing`, `generating_vectors`, `ready`, `failed`.

Flow: call `/process`. If the returned status is `ready`, search right away. Otherwise open the `/events` stream and wait for `ready`. Calling `/process` again for `failed` content retries it.

#### Live status with Server-Sent Events

`/events` sends the current status immediately, then every change as the workers report it, and closes after `ready` or `failed`. In the browser:

```js
const events = new EventSource(`/api/v1/content/${id}/events`);
events.addEventListener("status", (e) => {
  const { status } = JSON.parse(e.data);
  showStatus(status);
  if (status === "ready" || status === "failed") events.close();
});
```

From a terminal: `curl -N http://localhost:8000/api/v1/content/<id>/events`. Each message looks like `event: status` / `data: {"status": "transcribing"}`, plus a `: keep-alive` comment every 15 seconds.

The endpoint is `async`: a waiting client holds no thread, so the server keeps serving other requests. Status changes are passed around in memory, so this works within one backend process. Running several backend instances would need a shared channel (Postgres LISTEN/NOTIFY or a RabbitMQ status queue).

The workers update the status through an internal `PATCH /api/v1/content/{id}/status` endpoint, which needs the `X-Internal-API-Key` header and is hidden from the API docs.

### Search
| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/v1/search/` | Semantic search in one content item. Body: `query`, `content_id`, `top_k` (default 5). Optional `?user_id=` saves the search to history. Returns 409 until the content is `ready`. |

Results below `MIN_RELEVANCE_SCORE` are dropped, so an unrelated question returns an empty list. Overlapping transcript chunks are merged into one result with one time range.

### Auth
| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/v1/auth/register` | Register user |
| `POST` | `/api/v1/auth/login` | Login user |

### Users / History
| Method | Endpoint | Description |
|---|---|---|
| `PUT` | `/api/v1/users/profile` | Update user profile |
| `GET` | `/api/v1/users/history` | Get user search history |
| `DELETE` | `/api/v1/users/history/{id}` | Delete one history item |
| `DELETE` | `/api/v1/users/history` | Delete all user history |

---

## Environment Variables

There is **one** env file: copy `.env.example` to `.env` in the project root and fill it in.

- `docker compose` reads it and passes each container only the variables it needs.
- When a service runs locally (`uv run`), python-dotenv finds the root `.env` by searching parent folders.

| Variable | Used by | Notes |
|---|---|---|
| `DATABASE_URL` | backend, embedding_worker | PostgreSQL with pgvector (e.g. Supabase pooler URL) |
| `RABBITMQ_USER`, `RABBITMQ_PASS` | docker compose | Any values; RabbitMQ creates the user on first start |
| `INTERNAL_API_KEY` | backend, both workers | Shared secret for the internal status endpoint |
| `OPENAI_API_KEY` | backend, embedding_worker | Query and chunk embeddings |
| `EMBEDDING_ENGINE` | backend, embedding_worker | `openai` |
| `MIN_RELEVANCE_SCORE` | backend | Optional, default `0.3`. Minimum cosine similarity for a search result |
| `WHISPER_MODEL` | transcription_worker | Docker build arg, default `small` (`base` is faster, less accurate) |
| `RABBITMQ_URL`, `BACKEND_URL` | local runs only | Use `localhost`; compose sets the Docker-internal URLs itself |

---

## Run With Docker Compose

```bash
docker compose up --build
```

Services currently defined in `docker-compose.yml`:

- `backend` on `http://localhost:8000`
- `transcription_worker`
- `embedding_worker`
- `rabbitmq` and management UI on `http://localhost:15672`

---

## Local Development

Dependencies are managed with [uv](https://docs.astral.sh/uv/). Each service (`backend`, `transcription_worker`, `embedding_worker`) is its own uv project with a `pyproject.toml` and a committed `uv.lock`, and targets Python 3.12 (`.python-version`).

Install uv once: `pip install uv` or see the [install docs](https://docs.astral.sh/uv/getting-started/installation/).

### Backend

```bash
cd backend
uv sync
uv run uvicorn app:app --reload
```

### Transcription Worker

```bash
cd transcription_worker
uv sync
uv run python main.py
```

`torch` is pinned to the CPU-only PyTorch index in `pyproject.toml`, so no CUDA wheels are downloaded.

### Embedding Worker

```bash
cd embedding_worker
uv sync
uv run python main.py
```

### Managing dependencies

```bash
uv add <package>       # add a dependency (updates pyproject.toml + uv.lock)
uv remove <package>    # remove a dependency
uv lock --upgrade      # upgrade all locked versions
```

Commit both `pyproject.toml` and `uv.lock`. The Dockerfiles install with `uv sync --locked`, so the build fails if the lockfile is out of date.

---

## Tests

Each service has its own test suite. Run it from the service folder:

```bash
cd backend               # or embedding_worker / transcription_worker
uv run pytest
```

- **Docker must be running.** The backend and embedding worker tests start a throwaway Postgres + pgvector container. They never touch the database in `.env`.
- RabbitMQ, YouTube and OpenAI are replaced with fakes, so the default run is fast, free and offline apart from Docker.
- **Search quality suite** (backend): `uv run pytest -m semantic -s`. It embeds a realistic talk transcript (`backend/tests/fixtures/`) with the real OpenAI model, asks paraphrased and off-topic questions through `/search`, and checks the hit rates. It prints a report per question, needs `OPENAI_API_KEY`, and costs a fraction of a cent.
- **CI:** `.github/workflows/tests.yml` runs all three suites on every push and pull request. The search-quality job runs only if the repository has an `OPENAI_API_KEY` secret.

---

## Troubleshooting

### `ModuleNotFoundError` in `transcription_worker`

If you see import errors like `No module named 'extractors.base_extractor'`, verify:

- Imports reference `base_audio_extractor` (not `base_extractor`)
- You are running from `transcription_worker` directory with `python main.py`
- `transcription_worker/extractors/__init__.py` exists (it does in this repo)

---

## Project Structure

```
semantic-audio-search/
├── backend/
│   ├── api/routes/
│   ├── services/
│   ├── models/
│   ├── schemas/
│   ├── app.py
│   ├── pyproject.toml
│   └── uv.lock
├── transcription_worker/
│   ├── extractors/
│   └── main.py
├── embedding_worker/
│   └── main.py
├── docker-compose.yml
└── .env.example
```