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
- RabbitMQ integration for async processing
- `transcription_worker` with `yt-dlp + ffmpeg + Whisper`
- `embedding_worker` service scaffold (consumer loop exists; processing callback is still TODO)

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
| `GET` | `/api/v1/content/{id}/status` | Get processing status |

Possible statuses in code: `pending`, `extracting_media`, `transcribing`, `generating_vectors`, `ready`, `failed`.

### Search
| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/v1/search/` | Run semantic search for content |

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

At minimum, create root `.env` (copy from `.env.example`):

```env
DATABASE_URL=postgresql://user:password@localhost:5432/semantic_audio
RABBITMQ_USER=user
RABBITMQ_PASS=password
RABBITMQ_URL=amqp://user:password@rabbitmq:5672/
```

Worker-local `.env.example` files currently also include:

```env
INTERNAL_API_KEY=secured_api_key
```

`transcription_worker` additionally expects:

```env
BACKEND_URL=http://backend:8000
```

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