# Grafana Loki — Components & Architecture

Reference for the centralized logging stack in **AWS Account 2 (Monitoring)**.
Loki runs in **Microservice mode** with object storage in **Amazon S3**, and
ingests logs pushed from OpenTelemetry collectors across both accounts (via the
Transit Gateway).

> Loki is a horizontally scalable, multi-tenant log aggregation system inspired
> by Prometheus. It does **not** index the contents of logs — only a set of
> **labels** per log stream. This is what makes it cost-efficient at scale.

---

## 1. Core Concepts

| Concept | Description |
|---|---|
| **Log stream** | A set of log entries sharing the same set of labels (e.g. `{namespace="prod", app="api"}`). |
| **Labels** | The only thing Loki indexes. Keep them low-cardinality (avoid IDs, IPs, trace IDs). |
| **Chunk** | Compressed batch of log lines for a stream, flushed to object storage (S3). |
| **Index** | Maps labels → chunks. Stored in object storage using the **TSDB** index format. |
| **Tenant** | Logical isolation unit (`X-Scope-OrgID`). Enables multi-tenancy across teams/accounts. |

---

## 2. Deployment Modes

Loki can run in three modes from the **same binary**:

| Mode | Components | Use case |
|---|---|---|
| **Monolithic** | All targets in one process (`-target=all`) | Small / dev, < ~100 GB/day |
| **Simple Scalable (SSD)** | `read`, `write`, `backend` targets | Medium scale, simpler ops |
| **Microservice** ← *this stack* | Each component scaled independently | Large scale, fine-grained control |

We run **Microservice mode**: each component below is a separate, independently
scalable Kubernetes Deployment/StatefulSet.

---

## 3. Components

Loki splits into a **write path**, a **read path**, and **background/storage**
components.

### Write Path

#### Distributor
- **Stateless.** Entry point for all incoming log pushes (`/loki/api/v1/push`).
- Validates each stream (labels, line size, timestamps, tenant limits).
- Computes a hash of the stream labels and uses **consistent hashing** (via the
  hash ring) to route entries to the correct **Ingesters**.
- Replicates writes to `replication_factor` ingesters (default **3**) for
  durability before acknowledging the client.

#### Ingester
- **Stateful (StatefulSet).** Builds in-memory **chunks** per stream.
- Flushes chunks to **S3** when a chunk is full, idle, or reaches max age.
- Writes the corresponding **index** entries (TSDB) to object storage.
- Holds recent data in memory and serves it to queriers (so recent logs are
  queryable before being flushed).
- Uses a **Write-Ahead Log (WAL)** on disk to recover unflushed chunks after a
  restart/crash.

### Read Path

#### Query Frontend
- **Stateless.** Public entry point for queries (`/loki/api/v1/query_range`, etc.).
- **Splits** large queries by time and **shards** them for parallelism.
- **Caches** query results (and can cache index/chunks via the cache layer).
- Queues split sub-queries; does not execute them itself.

#### Query Scheduler
- **Stateless.** Decouples the queue from the Query Frontend so both can scale
  independently.
- Holds the queue of pending sub-queries and hands them to available Queriers.
- Recommended in large microservice deployments (otherwise the frontend embeds
  the queue).

#### Querier
- **Stateless (scaled by load).** Pulls sub-queries from the scheduler/frontend
  and executes them using **LogQL**.
- Fetches data from **both**:
  - **Ingesters** (recent, in-memory / WAL data), and
  - **S3** (historical chunks, via the Index Gateway for index lookups).
- Deduplicates replicated entries before returning results.

#### Index Gateway
- **Stateful-ish.** Serves **index** queries from object storage so Queriers and
  Rulers don't each download the index. Reduces S3 calls and speeds up reads.

### Background / Maintenance

#### Compactor
- **Singleton (run exactly one active).** Compacts and deduplicates the many
  per-ingester index files into a single optimized index per period.
- Applies **retention** and processes **deletes** (line/stream deletion requests).

#### Ruler
- **Stateful.** Evaluates **recording rules** and **alerting rules** written in
  LogQL on a schedule.
- Sends fired alerts to **Alertmanager**.

---

## 4. Storage & Caching

### Object Storage — Amazon S3
- Single backend for **both** chunks and the **TSDB index** (schema `v13`).
- No separate index database (DynamoDB/Cassandra) is needed in modern Loki.

```yaml
schema_config:
  configs:
    - from: 2024-01-01
      store: tsdb
      object_store: s3
      schema: v13
      index:
        prefix: loki_index_
        period: 24h

storage_config:
  aws:
    bucketnames: <loki-logs-bucket>
    region: <aws-region>
    s3forcepathstyle: false
```

### Caches (recommended for performance)
| Cache | Purpose | Backend |
|---|---|---|
| **Results cache** | Cache query-range results in the frontend | Memcached / Redis |
| **Chunks cache** | Cache fetched chunks for queriers | Memcached |
| **Index cache** | Cache index lookups (Index Gateway) | Memcached |

---

## 5. The Hash Ring

Distributors, Ingesters, (and optionally Rulers/Compactors) coordinate via a
**hash ring** for sharding, replication, and discovery.

- Backed by a KV store: **memberlist** (gossip, default), Consul, or etcd.
- memberlist is preferred in Kubernetes — no external dependency.

---

## 6. End-to-End Data Flow (this stack)

```
                         ┌─────────────────── AWS Account 2 (Monitoring) ───────────────────┐
 Account 1 + 2 Pods      │                                                                   │
 OpenTelemetry  ──push──►│  Distributor ─► Ingester ──flush──►  Amazon S3 (chunks + index)   │
 (via Transit Gateway)   │                    │                          ▲                   │
                         │                    │ WAL (disk)               │ index             │
                         │                    ▼                     Index Gateway            │
                         │   Grafana ─query─► Query Frontend ─► Query Scheduler ─► Querier ──┘
                         │                                                   │  ▲
                         │                                      reads recent │  │ reads historical
                         │                                          Ingester ┘  └ S3 / Index Gateway
                         │   Compactor ─► compaction + retention + deletes on S3
                         │   Ruler ─► evaluates LogQL rules ─► Alertmanager
                         └───────────────────────────────────────────────────────────────────┘
```

**Write:** OpenTelemetry → Distributor → (replicated) Ingesters → S3.
**Read:** Grafana → Query Frontend → Scheduler → Queriers → Ingesters (recent)
+ S3/Index Gateway (historical) → results returned & cached.

---

## 7. Scaling & Operational Notes

| Component | State | Scaling guidance |
|---|---|---|
| Distributor | Stateless | Scale with ingest volume (CPU-bound). |
| Ingester | Stateful (WAL) | Scale carefully; rollouts must respect the ring. |
| Query Frontend | Stateless | Few replicas; fronts all reads. |
| Query Scheduler | Stateless | 2+ for HA. |
| Querier | Stateless | Scale with query concurrency. |
| Index Gateway | Stateful | Scale with read load on the index. |
| Compactor | **Singleton** | Exactly one active — never run multiple. |
| Ruler | Stateful | Scale with number of rules; shard by tenant. |

**Best practices**
- Keep label cardinality **low** — labels are the index; high cardinality blows
  up cost and memory.
- Use `replication_factor: 3` for durability.
- Enable WAL on ingesters for crash recovery.
- Set retention via the **Compactor** (`retention_enabled: true`).
- Put **Memcached** in front of results/chunks/index for read performance.
- Use **memberlist** for the ring in Kubernetes.

---

## 8. References
- Loki architecture: https://grafana.com/docs/loki/latest/get-started/architecture/
- Components: https://grafana.com/docs/loki/latest/get-started/components/
- Deployment modes: https://grafana.com/docs/loki/latest/get-started/deployment-modes/
- TSDB index: https://grafana.com/docs/loki/latest/operations/storage/tsdb/
