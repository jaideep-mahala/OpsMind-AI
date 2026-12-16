# OpsMind AI

OpsMind AI is a local-first operations knowledge and incident investigation assistant. It indexes operational documents—such as runbooks, incident reports, logs, service configuration, and code—then uses retrieval-augmented generation (RAG) to answer questions with source citations. Its investigation agent can examine an alert, form hypotheses, search tenant-scoped evidence, and recommend next steps for a human to review.

The project is intended to help engineering and operations teams find useful context across scattered operational records, investigate incidents more consistently, and distinguish evidence-backed findings from uncertain ones. The difficult problem it addresses is not simply searching files: operational evidence is fragmented and heterogeneous, exact identifiers and conceptual questions need different retrieval techniques, and an assistant must avoid inventing causes when the available evidence is weak. OpsMind combines document parsing and chunking, dense and sparse retrieval, citation validation, abstention, tenant-scoped investigations, and an explicit human-approval workflow.

> **Safety boundary:** The investigation agent searches read-only tools and proposes actions; it does not execute operational changes. A human decision is recorded for each recommended action. This project is a development/demo system, not a production-hardened deployment recipe.

## What it includes

- **Knowledge ingestion:** Uploads and indexes supported documents, including Markdown, PDF, text/log, HTML, and supported code/configuration formats. Documents can be filtered, re-indexed, inspected by chunk, and managed in the web interface.
- **Retrieval and chat:** Dense, sparse (BM25), and reciprocal-rank-fusion hybrid retrieval, optional cross-encoder reranking, source citations, evidence thresholds, and abstention when evidence is insufficient.
- **Incident investigations:** A bounded LangGraph agent searches knowledge, incidents, logs, and configuration, records its trace and cited evidence, and returns a root-cause report with suggested actions.
- **User and organization workflows:** Signup/login, role-based access, organization-scoped records, rate limiting, audit events, and admin user management.
- **Evaluation:** Golden-question retrieval and generation evaluation, chunking/retrieval experiments, and prompt-injection test scripts.
- **Local infrastructure:** Docker Compose starts PostgreSQL, Qdrant, Redis, and MinIO. Ollama provides the local language model.

The checked-in evaluation report records experiments on a small sample corpus: hybrid retrieval without reranking was a strong default in those tests, while reranking improved some categories at substantially higher latency. These are dataset-specific findings, not a guarantee of production performance. See [docs/evaluation-report.md](docs/evaluation-report.md) for measurements and limitations.

## Architecture

```text
React + Vite web app (5173)
          │ /api proxy
          ▼
FastAPI backend (8000) ───── PostgreSQL (metadata, users, audit, query history)
          │                  Qdrant (vector index)
          │                  MinIO (uploaded objects)
          │
          ├── Redis ── Celery ingestion worker
          │        └── Celery investigations worker
          └── Ollama (local LLM)

ai-engine package: parsing → chunking → embeddings → retrieval/RAG → agent/evaluation
```

PostgreSQL stores application records, Qdrant stores searchable vectors, MinIO stores original and parsed document objects, and Redis brokers background jobs. The backend and workers use the shared `ai-engine` Python package. Ollama serves the configured local model.

## Project structure

```text
.
├── ai-engine/
│   ├── pyproject.toml, uv.lock
│   ├── src/opsmind_ai/
│   │   ├── agents/       # Investigation graph, prompts, tools, evidence guards
│   │   ├── embeddings/   # Dense and sparse embeddings
│   │   ├── evaluation/   # Datasets, metrics, generation/retrieval evaluation
│   │   ├── ingestion/    # File parsers and chunking strategies
│   │   ├── llm/          # LLM provider interface and Ollama client
│   │   ├── rag/          # Answer pipeline, prompts, citation validation
│   │   ├── retrieval/    # Search, fusion, reranking, context construction
│   │   ├── vectorstore/  # Qdrant integration
│   │   └── safety.py     # Output safety checks
│   └── tests/            # Engine, retrieval, ingestion, agent, and safety tests
├── apps/
│   └── backend/
│       ├── app/
│       │   ├── api/v1/endpoints/ # Auth, admin, documents, knowledge, chat, retrieval, investigations
│       │   ├── core/     # Settings, security, rate limits
│       │   ├── db/       # SQLAlchemy base and sessions
│       │   ├── models/   # Database models
│       │   ├── schemas/  # API request and response schemas
│       │   ├── services/ # AI, auth, audit, ingestion, RAG, storage
│       │   └── worker/   # Celery app and background tasks
│       ├── tests/
│       ├── alembic.ini
│       └── pyproject.toml, uv.lock
├── database/postgres/migrations/
│   ├── env.py, script.py.mako
│   └── versions/         # PostgreSQL schema revisions
├── data/
│   ├── samples/
│   │   ├── adversarial/  # Prompt-injection sample
│   │   ├── architecture/ # System overview
│   │   ├── code/         # Example source code
│   │   ├── configs/      # Docker and deployment configuration
│   │   ├── incident_reports/
│   │   ├── logs/
│   │   └── runbooks/
│   └── eval/             # Golden questions, scenarios, and saved results
├── docs/                 # Evaluation report and retrieval/chunking/agent experiment output
├── frontend/
│   ├── src/
│   │   ├── components/   # Shared layout, source cards, Markdown, UI components
│   │   ├── lib/          # API client, auth, types, hooks, formatting, SSE
│   │   └── pages/        # Chat, documents, investigations, inspector, admin, login
│   └── package.json, package-lock.json, Vite/TypeScript configuration
├── scripts/              # Ingestion, admin setup, investigation, evaluation, and diagnostics
├── compose.yaml          # PostgreSQL, Qdrant, Redis, MinIO
├── Makefile              # Common local run, test, and evaluation targets
└── .env.example          # Local environment variable template
```

## Requirements

For the commands below, use a Bash-compatible terminal (Linux, macOS, or WSL2 on Windows):

- Git
- Docker Engine/Desktop with the Docker Compose plugin
- Python 3.11 or newer
- [uv](https://docs.astral.sh/uv/)
- Node.js `20.19+` or `22.12+` and npm (Vite requirement recorded in the lockfile)
- [Ollama](https://ollama.com/) for local language-model responses
- `openssl` for generating the local JWT signing secret

The embedding and reranking models are downloaded by their Python libraries on first use. Ollama separately downloads the configured language model. First startup may therefore require an internet connection and significant disk space. Running the configured 9B language model on CPU can be slow; suitable hardware or a smaller Ollama model may be preferable.

## Run locally

### 1. Clone the repository

Replace the example URL with the HTTPS or SSH URL of the GitHub repository:

```bash
git clone https://github.com/OWNER/REPOSITORY.git
cd REPOSITORY
```

### 2. Configure local environment

```bash
cp .env.example .env
openssl rand -hex 32
```

Copy the output of `openssl` into `.env` as the value of `JWT_SECRET`. At minimum, replace the example database and MinIO passwords as well. Keep `.env` private: it is ignored by Git and must not be committed. The example file contains development defaults and is not suitable for deployment.

The main settings are:

| Variable | Purpose |
|---|---|
| `POSTGRES_*` | PostgreSQL database credentials and host |
| `QDRANT_URL` | Qdrant endpoint |
| `REDIS_URL`, `CELERY_BROKER_URL` | Redis connections for app/rate limiting and Celery queues |
| `MINIO_*` | MinIO endpoint, credentials, and bucket |
| `JWT_SECRET` | Signing key; must be at least 32 characters |
| `OLLAMA_BASE_URL`, `LLM_MODEL` | Ollama server and model tag |
| `EMBEDDING_MODEL` | Sentence-transformer embedding model |
| `RETRIEVAL_MODE`, `RERANK_ENABLED` | Retrieval strategy and optional reranking |
| `RAG_*`, `AGENT_*` | Context, evidence thresholds, and investigation limits |

### 3. Start the data services

```bash
make infra
```

This runs `docker compose up -d` and starts PostgreSQL, Qdrant, Redis, and MinIO in the background. Check their status with:

```bash
docker compose ps
```

### 4. Install backend dependencies and create the database schema

```bash
cd apps/backend
uv sync
uv run alembic -c alembic.ini upgrade head
cd ../..
```

`uv sync` installs the backend dependencies, development dependencies, and the local `ai-engine` package. The Alembic command applies all PostgreSQL migrations.

### 5. Install frontend dependencies

```bash
cd frontend
npm ci
cd ..
```

### 6. Start Ollama and download the configured model

In a separate terminal, start the Ollama service if it is not already running:

```bash
ollama serve
```

Then download the model configured in `.env` (the default is `qwen3.5:9b`):

```bash
ollama pull qwen3.5:9b
```

If you change `LLM_MODEL`, pull that exact model tag instead. The backend can start without a ready LLM, but chat and investigations require Ollama to be available.

### 7. Start the application processes

Run each command in its own terminal from the repository root:

```bash
make api
```

Starts FastAPI at `http://localhost:8000`.

```bash
make worker
```

Starts the Celery document-ingestion worker.

```bash
make worker-agent
```

Starts the Celery investigations worker. It listens on the dedicated `investigations` queue.

```bash
make web
```

Starts Vite at `http://localhost:5173`. Its development server proxies `/api` requests to the backend on port 8000.

### 8. Create an account and try the app

1. Open [http://localhost:5173](http://localhost:5173).
2. Use the signup option on the login screen to create the first organization and its admin account. Signup is enabled by default via `ALLOW_SIGNUP=true`.
3. Open **Documents**, upload a runbook, incident report, log, or configuration file, select a chunking strategy, and leave **Index immediately** enabled.
4. Wait for the document status to become **indexed**.
5. Open **Chat** and ask a question grounded in the uploaded material. Review the cited sources and abstention state in the response.
6. Open **Investigations** to submit an alert, follow its progress and evidence trace, and review its proposed actions. Decisions are recorded; no action is executed.
7. Admin users can manage users and inspect audit records from **Admin**.

Useful local endpoints:

- API documentation: [http://localhost:8000/docs](http://localhost:8000/docs)
- Liveness check: [http://localhost:8000/api/v1/health](http://localhost:8000/api/v1/health)
- Dependency readiness check: [http://localhost:8000/api/v1/health/ready](http://localhost:8000/api/v1/health/ready) (checks PostgreSQL, Qdrant, Redis, and MinIO)
- MinIO console: [http://localhost:9001](http://localhost:9001)
- Qdrant dashboard: [http://localhost:6333/dashboard](http://localhost:6333/dashboard)

The readiness endpoint does not check Ollama. A successful readiness response therefore does not by itself mean chat generation is ready.

## Common development commands

Run from the repository root:

```bash
make test
```

Runs the Python test suites in `ai-engine` and `apps/backend`.

```bash
cd frontend
npm run lint
npm run build
```

Runs the frontend linter and TypeScript/Vite production build.

```bash
make eval-retrieval
make eval-generation
```

Runs retrieval and generation evaluations. These commands expect a populated evaluation tenant/index and a reachable model; they are not first-run setup commands. See `data/eval/`, `scripts/`, and [docs/evaluation-report.md](docs/evaluation-report.md) for the datasets, scripts, output, and caveats.

## Configuration and security notes

- Default local addresses and ports are `5432` (PostgreSQL), `6333`/`6334` (Qdrant), `6379` (Redis), `9000`/`9001` (MinIO), `8000` (API), `5173` (frontend), and `11434` (Ollama).
- `make infra` must be run from the project root so Docker Compose can read `.env`.
- The app enforces tenant scoping in its application workflows, but the evaluation report notes remaining production concerns. In particular, review token-to-tenant/role mapping, secrets, TLS/cookie settings, signup policy, rate limiting, backups, monitoring, and deployment hardening before exposing any instance publicly.
- The investigation agent's recommendations require human review. Do not treat generated root causes or suggested actions as authoritative without checking the evidence and operational context.
- Uploaded data and model artifacts can be large. Docker volumes persist between runs; `docker compose down` stops containers but preserves those volumes.

## License

No license file is currently included. Until a license is added, do not assume the project is licensed for redistribution or reuse.
