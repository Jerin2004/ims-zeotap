# Incident Management System (IMS)

**Zeotap Infrastructure / SRE Intern Assignment**

A production-grade, resilient Incident Management System for monitoring distributed stacks with high-throughput signal ingestion, automated work item creation, and a workflow-driven UI.

---

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────┐
│                        DISTRIBUTED STACK                            │
│   [APIs]  [MCP Hosts]  [Cache]  [Queues]  [RDBMS]  [NoSQL]        │
└────────────────────────┬────────────────────────────────────────────┘
                         │ Signals (HTTP POST, up to 10k/sec)
                         ▼
┌─────────────────────────────────────────────────────────────────────┐
│                     FASTAPI BACKEND                                 │
│                                                                     │
│  ┌──────────────┐    ┌──────────────────────────────────────────┐  │
│  │ Rate Limiter │───▶│         asyncio.Queue (100k cap)         │  │
│  │ Token Bucket │    │         ← Backpressure Buffer →          │  │
│  └──────────────┘    └──────────────────┬───────────────────────┘  │
│                                         │                           │
│                              ┌──────────▼──────────┐               │
│                              │  4x Worker Coroutines│               │
│                              │  (batch flush, 200)  │               │
│                              └──────────────────────┘               │
│                        ┌────────┤         ├────────┐                │
│                         ▼       ▼         ▼        ▼                │
│                    [MongoDB] [Redis]  [Postgres] [Redis TS]         │
│                    Raw Sigs  Cache    Work Items  Aggregations       │
│                                                                     │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │  Workflow Engine                                             │   │
│  │  Strategy Pattern: Alert priority per component type        │   │
│  │  State Pattern:    OPEN→INVESTIGATING→RESOLVED→CLOSED       │   │
│  └─────────────────────────────────────────────────────────────┘   │
└──────────────────────────────┬──────────────────────────────────────┘
                               │ REST API
                         ┌─────▼─────┐
                         │  REACT    │
                         │ FRONTEND  │
                         │ Dashboard │
                         └───────────┘
```

---

## Tech Stack Decisions

| Layer | Choice | Reason |
|---|---|---|
| Backend | **FastAPI + Python 3.12** | Native async/await, Pydantic validation, auto-docs |
| Task Queue | **asyncio.Queue** | In-process, zero latency, handles bursts without external dependency |
| Raw Signals (Data Lake) | **MongoDB** | Schema-flexible, high write throughput, indexed by component/timestamp |
| Work Items (Source of Truth) | **PostgreSQL** | ACID transactions for status transitions and RCA |
| Hot Path Cache | **Redis** | Sub-millisecond dashboard reads, debounce counters, TTL-based cleanup |
| Time-series | **Redis per-minute counters** | Lightweight aggregation without TimescaleDB overhead |
| Frontend | **React + Vite** | Fast build, minimal config, SPA routing |
| ORM | **SQLAlchemy async + asyncpg** | Full async PostgreSQL, connection pooling |
| DB Driver (Mongo) | **Motor** | Async MongoDB driver |

---

## How Backpressure is Handled

The ingestion pipeline uses a **three-layer backpressure strategy**:

### Layer 1: Token Bucket Rate Limiter
- Every client IP is rate-limited to `15,000 signals/sec` via a token bucket algorithm
- Burst capacity of `3×` the rate allows for short spikes
- Returns `HTTP 429` when the bucket is empty

### Layer 2: asyncio.Queue with Fixed Capacity
- An in-memory `asyncio.Queue(maxsize=100,000)` sits between the HTTP handlers and the worker coroutines
- `put_nowait()` is used — if the queue is full, the signal is **dropped** and the API returns `HTTP 503`
- This ensures the HTTP layer never blocks even if all downstream storage is slow or unavailable

### Layer 3: Batched Async Workers
- 4 concurrent worker coroutines drain the queue in batches of 200
- Workers use exponential backoff retry on MongoDB write failures (3 attempts)
- Workers never block the ingestion path — queue filling is the only signal of saturation

```
Client → Rate Limiter → asyncio.Queue → Worker × 4 → MongoDB + PostgreSQL
         (HTTP 429)      (HTTP 503)      (retry)
```

---

## Design Patterns Used

### Strategy Pattern — Alerting
`app/core/alerting.py`

Each component type maps to a concrete `AlertStrategy`:
- `RDBMS_*` → `RDBMSAlertStrategy` → **P0**, PagerDuty, DBA + SRE teams
- `API_*` → `APIAlertStrategy` → **P1**, Slack, Backend + SRE
- `CACHE_*` → `CacheAlertStrategy` → **P2**, Slack, Platform team
- `MCP_*` / `QUEUE_*` → **P1**, PagerDuty, Infra + SRE
- Unknown → **P3**, log only

Strategy is resolved at runtime via prefix matching on `component_id`.

### State Pattern — Work Item Lifecycle
`app/core/state_machine.py`

Valid transitions enforced by the state machine:
```
OPEN → INVESTIGATING → RESOLVED → CLOSED
         ↑                ↑
         └── (back to OPEN)  └── (back to INVESTIGATING)
```
- `CLOSED` is a **terminal state** — requires a complete RCA object
- Missing or incomplete RCA raises `RCAIncompleteError` (HTTP 422)
- All transitions are validated before any DB write

---

## Setup & Running

### Prerequisites
- Docker and Docker Compose

### Quick Start

```bash
git clone <your-repo-url>
cd ims

# Start all services
docker compose up --build

# Wait for health checks to pass (~30 seconds)
# Frontend: http://localhost:3000
# Backend API docs: http://localhost:8000/docs
# Health check: http://localhost:8000/health
```

### Simulate a Failure

```bash
# Install httpx for the simulation script
pip install httpx

# Run the full RDBMS + MCP failure simulation
python scripts/simulate_failure.py

# Or target a different host
python scripts/simulate_failure.py --host http://localhost:8000
```

The simulation:
1. Sends 150 signals for `RDBMS_PRIMARY_01` → triggers P0 Work Item
2. Sends 120 signals for `CACHE_CLUSTER_01` → triggers P2 Work Item
3. Sends 110 signals for `MCP_HOST_EAST_01` → triggers P1 Work Item
4. Sends 100 signals for `API_GATEWAY_PROD` → triggers P1 Work Item
5. Sends 100 signals for `QUEUE_ORDERS_ASYNC` → triggers P1 Work Item

### Run Unit Tests

```bash
cd backend
pip install -r requirements.txt
pytest tests/ -v
```

---

## API Reference

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/v1/signals/` | Ingest single signal |
| `POST` | `/api/v1/signals/bulk` | Ingest up to 1000 signals |
| `GET` | `/api/v1/signals/` | Query raw signals from MongoDB |
| `GET` | `/api/v1/workitems/` | List work items (filterable) |
| `GET` | `/api/v1/workitems/dashboard` | Dashboard stats (Redis-cached) |
| `GET` | `/api/v1/workitems/{id}` | Get work item detail |
| `PATCH` | `/api/v1/workitems/{id}/transition` | Transition status + submit RCA |
| `GET` | `/api/v1/workitems/{id}/signals` | Get linked signals (MongoDB) |
| `GET` | `/health` | System health check |

Full interactive docs: `http://localhost:8000/docs`

---

## MTTR Calculation

MTTR is calculated automatically when a Work Item transitions to `CLOSED`:

```
MTTR = RCA.end_time - RCA.start_time  (in seconds)
```

The `start_time` represents when the incident began (set by the responder in the RCA form), and `end_time` is when the fix was confirmed applied. The average MTTR across all closed incidents is visible in the dashboard sidebar.

---

## Non-Functional Items (Bonus)

### Security
- Rate limiting prevents signal flooding / DDoS
- All DB credentials via environment variables (never hardcoded)
- CORS configured (restrict origins in production)
- Input validation via Pydantic (all payloads validated before processing)

### Performance
- asyncio.Queue decouples HTTP latency from storage latency
- Worker batch size (200) reduces MongoDB round-trips by 200×
- Redis cache for dashboard (10s TTL) eliminates repeated PostgreSQL aggregations
- PostgreSQL connection pool: 20 base + 40 overflow
- MongoDB indexes on `component_id`, `timestamp`, `work_item_id`

### Observability
- `/health` endpoint checks Redis, MongoDB, PostgreSQL
- Throughput metrics printed every 5 seconds: `signals/sec`, `queue depth`, `total processed`
- Structured logging throughout with level and timestamp
- All errors logged with stack traces

### Resilience
- MongoDB writes retry 3× with exponential backoff
- PostgreSQL connection pool with `pre_ping` for stale connection detection
- Worker errors caught and logged — workers restart after 1s back-off
- Queue overflow returns `HTTP 503` gracefully (no crash)
- Docker health checks on all services with `depends_on: condition: service_healthy`

---

## Project Structure

```
ims/
├── backend/
│   ├── app/
│   │   ├── api/          # FastAPI route handlers
│   │   ├── core/         # Config, rate limiter, alerting, state machine
│   │   ├── db/           # MongoDB, PostgreSQL, Redis clients
│   │   ├── models/       # Pydantic schemas + SQLAlchemy ORM
│   │   ├── workers/      # Signal processor (asyncio worker)
│   │   └── main.py       # App entrypoint + lifespan
│   ├── tests/
│   │   └── test_core.py  # Unit tests
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── api/          # API client
│   │   ├── pages/        # Dashboard + IncidentDetail
│   │   ├── App.jsx       # Shell with sidebar
│   │   └── main.jsx      # Entry point
│   ├── Dockerfile
│   └── vite.config.js
├── scripts/
│   ├── simulate_failure.py   # Failure simulation script
│   └── sample_events.json    # Sample signal payloads
├── docker-compose.yml
└── README.md
```

---

## Prompts & Planning

All prompts and planning markdowns used to create this project are in `docs/prompts.md` as required by submission guidelines.
