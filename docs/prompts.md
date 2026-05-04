# Prompts, Spec & Planning

> Required by submission guidelines: all prompts and plans used to create this repository.

---

## Assignment Analysis

**Key challenges identified from the spec:**

1. **10,000 signals/sec burst** — cannot block the HTTP layer waiting for DB writes
2. **Debounce logic** — 100 signals/10 seconds per component → 1 Work Item
3. **State machine** — mandatory transitions with RCA gate on CLOSED
4. **Three storage tiers** — MongoDB (raw), PostgreSQL (work items), Redis (cache)
5. **Strategy pattern** — different priorities per component type

---

## Architecture Decisions Made

### Why asyncio.Queue over Redis/Kafka for the buffer?

For an intern assignment with Docker Compose constraints, an in-process `asyncio.Queue` provides:
- Zero latency between HTTP layer and workers (no network hop)
- Simple backpressure via `put_nowait` + queue max size
- No external dependency just for buffering

In production, this would be replaced with Kafka or RabbitMQ for durability across restarts.

### Why Redis for debounce counters (not PostgreSQL)?

Debounce requires a per-component counter with a TTL (10-second window). Redis `INCR` + `EXPIRE` is atomic and sub-millisecond — perfect for this. PostgreSQL would require a dedicated table with background cleanup jobs.

### Why PostgreSQL for Work Items (not MongoDB)?

Work Item state transitions must be **transactional**:
- `FOR UPDATE` lock prevents concurrent workers from creating duplicate Work Items
- ACID guarantees that an RCA is atomically saved with the CLOSED status
- Aggregate queries (MTTR averages, status counts) are efficient with SQL

### Why MongoDB for raw signals?

Raw signals are:
- Schema-flexible (metadata varies by component type)
- Write-heavy, read-rarely
- Need to be queried by `component_id`, `work_item_id`, `timestamp`
- Perfect fit for document store with compound indexes

---

## Debounce Implementation Plan

```
Signal arrives for CACHE_CLUSTER_01
  → INCR Redis key ims:debounce:CACHE_CLUSTER_01 (with 10s TTL)
  → Check Redis ims:active_wi:CACHE_CLUSTER_01
     → If exists: tag signal with that work_item_id
     → If not + count >= 100: create Work Item in PostgreSQL
                               store work_item_id in Redis (5min TTL)
     → If not + count < 100: tag signal as "pending:{component_id}"
```

---

## State Machine Design

```python
OPEN         → [INVESTIGATING]
INVESTIGATING → [OPEN, RESOLVED]
RESOLVED     → [INVESTIGATING, CLOSED]  # CLOSED requires complete RCA
CLOSED       → []  # Terminal
```

RCA required fields for CLOSED:
- `root_cause_category`
- `fix_applied` (non-empty)
- `prevention_steps` (non-empty)
- `start_time` + `end_time`

---

## Alerting Strategy Matrix

| Component Prefix | Priority | Channel | Teams |
|---|---|---|---|
| RDBMS, DB | P0 | PagerDuty | dba-team, sre-oncall, engineering-leads |
| API | P1 | Slack | backend-team, sre-oncall |
| MCP | P1 | PagerDuty | infra-team, sre-oncall |
| QUEUE | P1 | Slack | messaging-team, sre-oncall |
| CACHE, NOSQL | P2 | Slack | platform-team / data-team |
| Unknown | P3 | Log | — |

---

## Test Plan

Unit tests cover:
1. State machine: all valid transitions
2. State machine: all invalid transitions raise `InvalidTransitionError`
3. RCA validation: missing fields raise `RCAIncompleteError`
4. Alerting: correct priority for each component type prefix
5. Alerting: correct alert result fields (message, channel, notify_teams)

---

## Submission Checklist

- [x] Running application (Docker Compose)
- [x] README with architecture diagram
- [x] Backpressure section in README
- [x] `/health` endpoint
- [x] Throughput metrics every 5 seconds
- [x] Rate limiter on ingestion API
- [x] Debounce logic (100 signals → 1 Work Item)
- [x] Mandatory RCA for CLOSED
- [x] MTTR calculation
- [x] State Pattern for Work Item lifecycle
- [x] Strategy Pattern for alerting
- [x] MongoDB (raw signals), PostgreSQL (work items), Redis (cache)
- [x] React frontend: live feed, incident detail, RCA form
- [x] Unit tests for state machine + RCA validation
- [x] Retry logic for MongoDB writes
- [x] Simulation script + sample events JSON
- [x] Prompts/spec/plans markdown
- [x] GitHub repository
